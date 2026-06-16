"""Tests unitaires pour le connecteur Shopify (SHOP-01..04).

12+ tests couvrant :
- SHOP-01 : fetch_order_facts() retourne un dict de faits non-PII sur match commande+email
- SHOP-02 : return_eligible calculé depuis processedAt + fenêtre + refundable
- SHOP-03 : aucune PII dans les faits ni dans le passage d'enrichissement
- SHOP-04 : tous les échecs retournent None, ne lèvent jamais

Tous les tests utilisent HTTPXMock (pytest-httpx) — zéro appel Shopify réel en CI.
Les settings Shopify sont monkeypatched directement sur src.integrations.shopify.settings.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from pydantic import SecretStr

from src.integrations.shopify import (
    SHOPIFY_PASSAGE_ID,
    build_enrichment_passage,
    extract_order_identifiers,
    fetch_order_facts,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SHOPIFY_API_VERSION = "2026-04"
_MOCK_DOMAIN = "teststore.myshopify.com"
_MOCK_TOKEN = "test-token-abc123"
_MOCK_URL = f"https://{_MOCK_DOMAIN}/admin/api/{_SHOPIFY_API_VERSION}/graphql.json"


def _processed_at(days_ago: int = 5) -> str:
    """Retourne un processedAt ISO8601 UTC, days_ago jours dans le passé."""
    dt = datetime.now(tz=timezone.utc) - timedelta(days=days_ago)
    return dt.isoformat().replace("+00:00", "Z")


def _order_node(
    processed_at: str | None = None,
    fulfillment: str = "FULFILLED",
    refundable: bool = True,
    extra_pii: bool = False,
) -> dict:
    """Construit un nœud GraphQL Order factice.

    Quand extra_pii=True, ajoute email/customer/shippingAddress pour vérifier
    que _extract_pii_safe_facts() ne lit PAS ces champs (SHOP-03).
    """
    node: dict = {
        "name": "#1001",
        "processedAt": processed_at or _processed_at(days_ago=5),
        "displayFulfillmentStatus": fulfillment,
        "returnStatus": "NO_RETURN",
        "refundable": refundable,
        "currencyCode": "EUR",
        "currentTotalPriceSet": {
            "shopMoney": {
                "amount": "59.99",
                "currencyCode": "EUR",
            }
        },
        "fulfillments": [
            {
                "displayStatus": "DELIVERED",
                "trackingInfo": [
                    {
                        "company": "DHL",
                        "number": "JD123456789",
                        "url": "https://track.dhl.com/JD123456789",
                    }
                ],
            }
        ],
    }
    if extra_pii:
        node["email"] = "customer@example.com"
        node["customer"] = {"firstName": "Jean", "lastName": "Dupont"}
        node["shippingAddress"] = {"address1": "1 rue de la Paix", "city": "Paris"}
    return node


def _graphql_response(node: dict | None = None, empty: bool = False) -> dict:
    """Construit une réponse GraphQL Shopify factice."""
    if empty:
        return {"data": {"orders": {"edges": []}}}
    return {"data": {"orders": {"edges": [{"node": node or _order_node()}]}}}


def _mock_settings(monkeypatch: pytest.MonkeyPatch, *, enabled: bool = True) -> None:
    """Active ou désactive le connecteur Shopify via monkeypatch."""
    if enabled:
        monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_SHOP_DOMAIN", _MOCK_DOMAIN)
        monkeypatch.setattr(
            "src.integrations.shopify.settings.SHOPIFY_ADMIN_TOKEN",
            SecretStr(_MOCK_TOKEN),
        )
        monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_RETURN_WINDOW_DAYS", 30)
        monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_API_VERSION", _SHOPIFY_API_VERSION)
        monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_TIMEOUT", 5.0)
    else:
        monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_SHOP_DOMAIN", None)
        monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_ADMIN_TOKEN", None)


# ---------------------------------------------------------------------------
# SHOP-01 — fetch_order_facts retourne des faits sur match valide
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_fetch_order_facts_success(httpx_mock, monkeypatch):
    """SHOP-01: fetch_order_facts() retourne les faits non-PII sur match commande+email."""
    _mock_settings(monkeypatch)
    httpx_mock.add_response(json=_graphql_response(_order_node()))

    facts = await fetch_order_facts("Bonjour, commande #1001 email customer@example.com")

    assert facts is not None
    assert facts["order_name"] == "#1001"
    assert facts["fulfillment_status"] == "FULFILLED"
    assert "tracking_company" in facts
    assert facts["tracking_company"] == "DHL"
    assert facts["tracking_number"] == "JD123456789"
    assert "return_eligible" in facts
    assert "currency" in facts


@pytest.mark.asyncio
async def test_orders_query_uses_combined_name_email_filter(httpx_mock, monkeypatch):
    """SHOP-01 Anti-IDOR: le filtre GraphQL combine name:#XXXX ET email:YYY via variables."""
    _mock_settings(monkeypatch)
    httpx_mock.add_response(json=_graphql_response(_order_node()))

    await fetch_order_facts("commande #1001 customer@example.com")

    requests = httpx_mock.get_requests()
    assert len(requests) == 1
    body = json.loads(requests[0].content)

    # Les identifiants sont passés en VARIABLE, pas interpolés dans le document
    assert "variables" in body
    assert "query_str" in body["variables"]
    assert body["variables"]["query_str"] == "name:#1001 email:customer@example.com"

    # Le document GraphQL est séparé des variables
    assert "query" in body
    assert "query_str" not in body["query"].replace("$query_str", "")  # seul le paramètre existe


# ---------------------------------------------------------------------------
# SHOP-02 — Calcul return_eligible
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_return_eligible_within_window(httpx_mock, monkeypatch):
    """SHOP-02: return_eligible=True si commande < 30 jours et refundable=True."""
    _mock_settings(monkeypatch)
    node = _order_node(processed_at=_processed_at(days_ago=5), refundable=True)
    httpx_mock.add_response(json=_graphql_response(node))

    facts = await fetch_order_facts("commande #1001 customer@example.com")

    assert facts is not None
    assert facts["return_eligible"] is True


@pytest.mark.asyncio
async def test_return_eligible_outside_window(httpx_mock, monkeypatch):
    """SHOP-02: return_eligible=False si commande > 30 jours (même si refundable=True)."""
    _mock_settings(monkeypatch)
    node = _order_node(processed_at=_processed_at(days_ago=60), refundable=True)
    httpx_mock.add_response(json=_graphql_response(node))

    facts = await fetch_order_facts("commande #1001 customer@example.com")

    assert facts is not None
    assert facts["return_eligible"] is False


@pytest.mark.asyncio
async def test_return_not_eligible_when_not_refundable(httpx_mock, monkeypatch):
    """SHOP-02: return_eligible=False si refundable=False (peu importe la date)."""
    _mock_settings(monkeypatch)
    node = _order_node(processed_at=_processed_at(days_ago=5), refundable=False)
    httpx_mock.add_response(json=_graphql_response(node))

    facts = await fetch_order_facts("commande #1001 customer@example.com")

    assert facts is not None
    assert facts["return_eligible"] is False


# ---------------------------------------------------------------------------
# SHOP-03 — PII boundary : aucune PII dans facts ni dans le passage
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_pii_in_facts_dict(httpx_mock, monkeypatch):
    """SHOP-03: le dict de faits ne contient aucune PII même si la réponse GraphQL en contient."""
    _mock_settings(monkeypatch)
    # extra_pii=True simule Shopify qui retourne plus de champs — doivent être ignorés
    node = _order_node(extra_pii=True)
    httpx_mock.add_response(json=_graphql_response(node))

    facts = await fetch_order_facts("commande #1001 customer@example.com")

    assert facts is not None

    # Aucune clé PII
    pii_keys = {"email", "customer", "customer_name", "name_first", "billing_address", "shipping_address", "phone"}
    for key in pii_keys:
        assert key not in facts, f"Clé PII trouvée dans facts: {key}"

    # Aucune valeur contenant "@" (email shape)
    for k, v in facts.items():
        assert "@" not in str(v), f"Valeur PII (email) trouvée dans facts[{k!r}]: {v!r}"


@pytest.mark.asyncio
async def test_no_pii_in_passage_text(httpx_mock, monkeypatch):
    """SHOP-03: le texte du passage d'enrichissement ne contient aucune PII."""
    _mock_settings(monkeypatch)
    node = _order_node(extra_pii=True)
    httpx_mock.add_response(json=_graphql_response(node))

    facts = await fetch_order_facts("commande #1001 customer@example.com")
    assert facts is not None

    passage = build_enrichment_passage(facts)

    assert "@" not in passage["text"], "Email shape trouvée dans passage['text']"
    assert "customer@example.com" not in passage["text"]
    assert "Jean" not in passage["text"]
    assert "Dupont" not in passage["text"]


@pytest.mark.asyncio
async def test_enrichment_passage_shape(httpx_mock, monkeypatch):
    """SHOP-03/SHOP-01: le passage d'enrichissement a exactement les 10 clés RAG attendues."""
    _mock_settings(monkeypatch)
    httpx_mock.add_response(json=_graphql_response(_order_node()))

    facts = await fetch_order_facts("commande #1001 customer@example.com")
    assert facts is not None

    passage = build_enrichment_passage(facts)

    required_keys = {"id", "text", "score", "document_id", "title", "source_url", "filename", "page_no", "headings", "chunk_index"}
    assert set(passage.keys()) == required_keys

    assert passage["id"] == SHOPIFY_PASSAGE_ID
    assert passage["id"] == "shopify:order"
    assert passage["document_id"] == "shopify"
    assert passage["score"] >= 3.0
    assert passage["title"] is not None
    assert isinstance(passage["text"], str)
    assert len(passage["text"]) > 0


# ---------------------------------------------------------------------------
# SHOP-04 — Dégradation gracieuse : toujours None, jamais d'exception
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_timeout_returns_none(httpx_mock, monkeypatch):
    """SHOP-04: timeout Shopify → None (pas d'exception levée)."""
    _mock_settings(monkeypatch)
    httpx_mock.add_exception(httpx.TimeoutException("connect timeout"))

    result = await fetch_order_facts("commande #1001 customer@example.com")

    assert result is None


@pytest.mark.asyncio
async def test_http_error_returns_none(httpx_mock, monkeypatch):
    """SHOP-04: HTTP 500 Shopify → None (pas d'exception levée)."""
    _mock_settings(monkeypatch)
    httpx_mock.add_response(status_code=500, text="Internal Server Error")

    result = await fetch_order_facts("commande #1001 customer@example.com")

    assert result is None


@pytest.mark.asyncio
async def test_graphql_error_returns_none(httpx_mock, monkeypatch):
    """SHOP-04: réponse GraphQL avec errors[] → None (HTTP 200 mais erreur applicative)."""
    _mock_settings(monkeypatch)
    httpx_mock.add_response(
        json={"errors": [{"message": "Field 'orders' doesn't exist on type 'QueryRoot'"}], "data": None}
    )

    result = await fetch_order_facts("commande #1001 customer@example.com")

    assert result is None


@pytest.mark.asyncio
async def test_missing_identifiers_returns_none(httpx_mock, monkeypatch):
    """SHOP-04: message sans numéro de commande ni email → None, aucune requête HTTP."""
    _mock_settings(monkeypatch)

    result = await fetch_order_facts("Bonjour, j'ai un problème général avec votre service.")

    assert result is None
    # Aucun appel HTTP ne doit être fait si les identifiants manquent
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_email_mismatch_returns_none(httpx_mock, monkeypatch):
    """SHOP-04 Anti-IDOR: edges vides (email ne correspond pas) → None."""
    _mock_settings(monkeypatch)
    httpx_mock.add_response(json=_graphql_response(empty=True))

    result = await fetch_order_facts("commande #1001 mauvais@email.com")

    assert result is None


@pytest.mark.asyncio
async def test_disabled_when_unconfigured(httpx_mock, monkeypatch):
    """SHOP-04: connecteur désactivé si SHOPIFY_SHOP_DOMAIN=None → None, aucune requête HTTP."""
    _mock_settings(monkeypatch, enabled=False)

    result = await fetch_order_facts("commande #1001 customer@example.com")

    assert result is None
    assert httpx_mock.get_requests() == []
