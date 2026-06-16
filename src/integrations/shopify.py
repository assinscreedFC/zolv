"""Connecteur Shopify read-only — enrichissement RAG pour commandes et retours (Phase 11).

Fournit :
- fetch_order_facts(message) → dict | None  : faits non-PII d'une commande Shopify
- build_enrichment_passage(facts) → dict    : passage RAG compatible guardrail/draft
- extract_order_identifiers(message) → (order_number, email)
- SHOPIFY_PASSAGE_ID                        : id synthétique stable "shopify:order"
- ORDERS_QUERY                              : document GraphQL (pas de champs PII)

Contraintes de sécurité (SHOP-03, T-11-02) :
- _extract_pii_safe_facts() ne lit JAMAIS node["email"], node["customer"],
  node["billingAddress"], node["shippingAddress"] ni node["phone"].
- fetch_order_facts() ne logue JAMAIS l'email ni le token (T-11-03).
- Aucun attribut de span OTel n'est positionné (T-11-04).
- Le filtre combiné name+email dans query_str prévient l'IDOR (T-11-01, T-11-05).

SHOP-04 : fetch_order_facts() ne lève JAMAIS — tous les échecs retournent None.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes publiques
# ---------------------------------------------------------------------------

SHOPIFY_PASSAGE_ID = "shopify:order"

_SHOPIFY_DOCUMENT_ID = "shopify"
_SHOPIFY_TITLE = "Données commande Shopify"

# Regex extraction d'identifiants depuis le message client (Pattern 5 RESEARCH)
# Order number : 4 à 10 chiffres (préfixe # optionnel), capturé sans le #
_ORDER_RE = re.compile(r"#?\b(\d{4,10})\b")
# Email : RFC-5321 simplifié, suffisant pour la validation d'entrée
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

# ---------------------------------------------------------------------------
# Document GraphQL — AUCUN champ PII (email, customer, address, phone)
# (Pattern 2 RESEARCH — filtre combiné via $query_str en variable, pas interpolé)
# ---------------------------------------------------------------------------

ORDERS_QUERY = """
query GetOrderFacts($query_str: String!) {
  orders(first: 1, query: $query_str) {
    edges {
      node {
        name
        processedAt
        displayFulfillmentStatus
        returnStatus
        refundable
        currencyCode
        currentTotalPriceSet {
          shopMoney {
            amount
            currencyCode
          }
        }
        fulfillments(first: 1) {
          displayStatus
          trackingInfo(first: 1) {
            company
            number
            url
          }
        }
      }
    }
  }
}
""".strip()


# ---------------------------------------------------------------------------
# Fonctions publiques
# ---------------------------------------------------------------------------


def extract_order_identifiers(message: str) -> tuple[str | None, str | None]:
    """Extrait le numéro de commande (chiffres seulement) et l'email depuis le message.

    Args:
        message: Texte brut du message client.

    Returns:
        (order_number, email) — chacun None si absent du message.
    """
    order_match = _ORDER_RE.search(message)
    email_match = _EMAIL_RE.search(message)
    order_number = order_match.group(1) if order_match else None
    email = email_match.group(0) if email_match else None
    return order_number, email


def _compute_return_eligible(processed_at: str, return_window_days: int, refundable: bool) -> bool:
    """Calcule l'éligibilité au retour depuis la date d'achat, la fenêtre et refundable.

    Args:
        processed_at: Date ISO8601 UTC de la commande (champ processedAt Shopify).
        return_window_days: Nombre de jours de la fenêtre de retour (SHOPIFY_RETURN_WINDOW_DAYS).
        refundable: Booléen Shopify — False si le remboursement est bloqué.

    Returns:
        True si la commande est dans la fenêtre et remboursable, False sinon.
    """
    if not refundable:
        return False
    try:
        order_date = datetime.fromisoformat(processed_at.replace("Z", "+00:00"))
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=return_window_days)
        return order_date >= cutoff
    except (ValueError, TypeError):
        return False


def _extract_pii_safe_facts(node: dict) -> dict:
    """Extrait uniquement les champs non-PII du nœud GraphQL Shopify.

    SHOP-03 / T-11-02 : NE LIT JAMAIS node["email"], node["customer"],
    node["billingAddress"], node["shippingAddress"] ni node["phone"].
    Seuls les champs de la liste d'autorisation (safe fields RESEARCH) sont lus.

    Args:
        node: Nœud GraphQL Order retourné par Shopify.

    Returns:
        Dict de faits non-PII prêt à être injecté dans build_enrichment_passage().
    """
    fulfillments = node.get("fulfillments") or []
    f0 = fulfillments[0] if fulfillments else {}
    tracking_list = (f0.get("trackingInfo") or []) if f0 else []
    tracking = tracking_list[0] if tracking_list else {}
    money = (node.get("currentTotalPriceSet") or {}).get("shopMoney") or {}

    return {
        "order_name": node.get("name"),
        "processed_at": node.get("processedAt"),
        "fulfillment_status": node.get("displayFulfillmentStatus"),
        "tracking_company": tracking.get("company"),
        "tracking_number": tracking.get("number"),
        "tracking_url": tracking.get("url"),
        "return_status": node.get("returnStatus"),
        "return_eligible": _compute_return_eligible(
            node.get("processedAt") or "",
            settings.SHOPIFY_RETURN_WINDOW_DAYS,
            bool(node.get("refundable")),
        ),
        "currency": node.get("currencyCode") or money.get("currencyCode"),
        "total_amount": money.get("amount"),
    }


def build_enrichment_passage(facts: dict) -> dict:
    """Construit le passage d'enrichissement RAG compatible guardrail/draft.

    Le texte est construit depuis `facts` uniquement — jamais depuis le nœud brut.
    Les facts ne contenant aucune PII, le passage est garanti PII-free (SHOP-03).

    Score = 3.0 → sigmoid(3.0) ≈ 0.952 > RELEVANCE_FLOOR=0.30 (Pattern 3 RESEARCH).
    Le passage doit être PRÉPENDU à passages_dicts (guardrail lit passages[0]).

    Args:
        facts: Dict retourné par _extract_pii_safe_facts() ou fetch_order_facts().

    Returns:
        Passage dict au format RAG (10 clés : id, text, score, document_id, title,
        source_url, filename, page_no, headings, chunk_index).
    """
    order_name = facts.get("order_name") or "?"
    fulfillment = facts.get("fulfillment_status") or "inconnu"
    return_eligible = facts.get("return_eligible")
    return_status = facts.get("return_status")
    tracking_company = facts.get("tracking_company")
    tracking_number = facts.get("tracking_number")
    total_amount = facts.get("total_amount")
    currency = facts.get("currency")
    processed_at = facts.get("processed_at")

    lines = [f"Commande {order_name} — statut expédition : {fulfillment}."]

    if processed_at:
        try:
            dt = datetime.fromisoformat(processed_at.replace("Z", "+00:00"))
            lines.append(f"Date de commande : {dt.strftime('%d/%m/%Y')}.")
        except (ValueError, TypeError):
            pass

    if tracking_company and tracking_number:
        lines.append(f"Transporteur : {tracking_company}, numéro de suivi : {tracking_number}.")
    elif tracking_number:
        lines.append(f"Numéro de suivi : {tracking_number}.")

    if total_amount and currency:
        lines.append(f"Montant total : {total_amount} {currency}.")

    if return_eligible is True:
        lines.append("Retour éligible : oui.")
    elif return_eligible is False:
        lines.append("Retour éligible : non.")

    if return_status and return_status != "NO_RETURN":
        lines.append(f"Statut retour : {return_status}.")

    text = " ".join(lines)

    return {
        "id": SHOPIFY_PASSAGE_ID,
        "text": text,
        "score": 3.0,
        "document_id": _SHOPIFY_DOCUMENT_ID,
        "title": _SHOPIFY_TITLE,
        "source_url": None,
        "filename": None,
        "page_no": None,
        "headings": None,
        "chunk_index": 0,
    }


async def fetch_order_facts(message: str) -> dict | None:
    """Récupère les faits non-PII d'une commande Shopify depuis le message client.

    Filtre combiné name+email → anti-IDOR (T-11-01) : Shopify retourne edges vides
    si l'email ne correspond pas au numéro de commande.

    SHOP-04 : ne lève JAMAIS — tous les échecs (timeout, HTTP, GraphQL, identifiants
    manquants, connecteur désactivé) retournent None.

    Args:
        message: Texte brut du message client (contient idéalement #order + email).

    Returns:
        Dict de faits non-PII, ou None sur tout échec/désactivation.
    """
    # Connecteur désactivé si variables d'environnement absentes (SHOP-04)
    if not settings.SHOPIFY_SHOP_DOMAIN or not settings.SHOPIFY_ADMIN_TOKEN:
        return None

    # Extraction des identifiants (SHOP-04 : identifiants manquants → None, pas d'appel HTTP)
    order_number, email = extract_order_identifiers(message)
    if not order_number or not email:
        return None

    # Filtre combiné — les deux identifiants en variable GraphQL (T-11-05, anti-injection)
    query_str = f"name:#{order_number} email:{email}"
    url = (
        f"https://{settings.SHOPIFY_SHOP_DOMAIN}"
        f"/admin/api/{settings.SHOPIFY_API_VERSION}/graphql.json"
    )

    try:
        async with httpx.AsyncClient(timeout=settings.SHOPIFY_TIMEOUT) as client:
            resp = await client.post(
                url,
                json={"query": ORDERS_QUERY, "variables": {"query_str": query_str}},
                headers={
                    "X-Shopify-Access-Token": settings.SHOPIFY_ADMIN_TOKEN.get_secret_value(),
                    "Content-Type": "application/json",
                },
            )
            resp.raise_for_status()  # raise_for_status INSIDE the async with block (Pitfall 6)

        # resp.json() hors du bloc — body déjà bufférisé, client fermé
        data = resp.json()

        # Pitfall 7 : GraphQL retourne toujours HTTP 200, erreurs dans data["errors"]
        if data.get("errors"):
            logger.warning("shopify: graphql errors order=%s", order_number)
            return None

        edges = data.get("data", {}).get("orders", {}).get("edges", [])
        if not edges:
            # Anti-IDOR : email ne correspond pas → edges vides → None
            return None

        return _extract_pii_safe_facts(edges[0]["node"])

    except httpx.TimeoutException:
        logger.warning("shopify: timeout after %ss order=%s", settings.SHOPIFY_TIMEOUT, order_number)
        return None
    except httpx.HTTPStatusError as exc:
        logger.warning("shopify: HTTP %s order=%s", exc.response.status_code, order_number)
        return None
    except Exception:
        logger.exception("shopify: unexpected error order=%s", order_number)
        return None
