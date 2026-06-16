"""Tests Nyquist — couverture des branches résiduelles de src/integrations/shopify.py.

Audit 2026-06-17 : 6 branches non couvertes identifiées via coverage (87%) :
- L.121-122 : _compute_return_eligible → bad processedAt string → False
- L.194-195 : build_enrichment_passage → bad processed_at → skip date line
- L.199-200 : build_enrichment_passage → tracking_number sans company
- L.207-208 : build_enrichment_passage → return_eligible=False → "Retour éligible : non"
- L.211     : build_enrichment_passage → return_status != "NO_RETURN"
- L.293-295 : fetch_order_facts → exception non-httpx → None via catch-all

Tous les tests : zéro infra live (HTTPXMock ou appel direct de fonctions pures).
"""
from __future__ import annotations

import httpx
import pytest

from src.integrations.shopify import (
    _compute_return_eligible,  # type: ignore[attr-defined]
    build_enrichment_passage,
    fetch_order_facts,
)


# ---------------------------------------------------------------------------
# Helpers partagés
# ---------------------------------------------------------------------------

def _facts_base(
    *,
    return_eligible: bool = True,
    return_status: str = "NO_RETURN",
    tracking_company: str | None = "DHL",
    tracking_number: str | None = "JD123",
    processed_at: str | None = "2026-06-10T00:00:00Z",
) -> dict:
    """Construit un dict de faits minimal pour tester build_enrichment_passage."""
    return {
        "order_name": "#1001",
        "processed_at": processed_at,
        "fulfillment_status": "FULFILLED",
        "tracking_company": tracking_company,
        "tracking_number": tracking_number,
        "tracking_url": None,
        "return_status": return_status,
        "return_eligible": return_eligible,
        "currency": "EUR",
        "total_amount": "49.90",
    }


# ---------------------------------------------------------------------------
# SHOP-02 — _compute_return_eligible : branche bad-date (L.121-122)
# ---------------------------------------------------------------------------


def test_compute_return_eligible_returns_false_on_invalid_date():
    """SHOP-02: processedAt non parseable → False (branche ValueError/TypeError, L.121-122)."""
    # Arrange
    bad_date = "not-a-date"
    window_days = 30
    refundable = True

    # Act
    result = _compute_return_eligible(bad_date, window_days, refundable)

    # Assert
    assert result is False


def test_compute_return_eligible_returns_false_on_empty_string():
    """SHOP-02: processedAt='' (valeur sentinelle de _extract_pii_safe_facts) → False sans lever (L.121-122)."""
    # Note: _extract_pii_safe_facts passe `node.get("processedAt") or ""` — jamais None ici.
    result = _compute_return_eligible("", 30, True)
    assert result is False


# ---------------------------------------------------------------------------
# SHOP-02 — build_enrichment_passage : return_eligible=False (L.207-208)
# ---------------------------------------------------------------------------


def test_build_enrichment_passage_return_not_eligible_text():
    """SHOP-02: passage indique 'Retour éligible : non' quand return_eligible=False (L.207-208)."""
    # Arrange
    facts = _facts_base(return_eligible=False)

    # Act
    passage = build_enrichment_passage(facts)

    # Assert — texte passage contient la mention "non"
    assert "Retour éligible : non" in passage["text"]
    assert "Retour éligible : oui" not in passage["text"]


# ---------------------------------------------------------------------------
# SHOP-02 — build_enrichment_passage : return_status != NO_RETURN (L.211)
# ---------------------------------------------------------------------------


def test_build_enrichment_passage_includes_non_default_return_status():
    """SHOP-02: return_status actif inclus dans le texte du passage (L.211)."""
    # Arrange
    facts = _facts_base(return_eligible=True, return_status="RETURN_IN_PROGRESS")

    # Act
    passage = build_enrichment_passage(facts)

    # Assert
    assert "RETURN_IN_PROGRESS" in passage["text"]


# ---------------------------------------------------------------------------
# SHOP-01 — build_enrichment_passage : tracking sans company (L.199-200)
# ---------------------------------------------------------------------------


def test_build_enrichment_passage_tracking_number_without_company():
    """SHOP-01: passage inclut le numéro de suivi même sans transporteur (L.199-200)."""
    # Arrange
    facts = _facts_base(tracking_company=None, tracking_number="JD999")

    # Act
    passage = build_enrichment_passage(facts)

    # Assert
    assert "JD999" in passage["text"]
    # L'entreprise ne doit pas apparaître (elle est None)
    assert "DHL" not in passage["text"]
    # Formulation du elif (pas du if principal qui inclut le transporteur)
    assert "Numéro de suivi : JD999" in passage["text"]


# ---------------------------------------------------------------------------
# SHOP-01 — build_enrichment_passage : bad processed_at → skip date line (L.194-195)
# ---------------------------------------------------------------------------


def test_build_enrichment_passage_bad_processed_at_skips_date_line():
    """SHOP-01: processedAt non parseable → ligne date omise, passage reste valide (L.194-195)."""
    # Arrange
    facts = _facts_base(processed_at="not-a-date")

    # Act
    passage = build_enrichment_passage(facts)

    # Assert — pas de crash, texte toujours non vide
    assert isinstance(passage["text"], str)
    assert len(passage["text"]) > 0
    # La ligne "Date de commande" ne doit pas apparaître
    assert "Date de commande" not in passage["text"]


# ---------------------------------------------------------------------------
# SHOP-04 — fetch_order_facts : catch-all Exception (L.293-295)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_fetch_order_facts_catch_all_exception_returns_none(httpx_mock, monkeypatch):
    """SHOP-04: exception non-httpx dans fetch_order_facts → None via catch-all (L.293-295)."""
    from pydantic import SecretStr

    # Arrange — connecteur activé
    monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_SHOP_DOMAIN", "teststore.myshopify.com")
    monkeypatch.setattr(
        "src.integrations.shopify.settings.SHOPIFY_ADMIN_TOKEN",
        SecretStr("test-token"),
    )
    monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_API_VERSION", "2026-04")
    monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_TIMEOUT", 5.0)
    monkeypatch.setattr("src.integrations.shopify.settings.SHOPIFY_RETURN_WINDOW_DAYS", 30)

    # Simuler une exception non-httpx (e.g. json decode error, etc.)
    httpx_mock.add_exception(ValueError("unexpected non-httpx error"))

    # Act
    result = await fetch_order_facts("commande #1001 customer@example.com")

    # Assert — retourne None, ne lève pas
    assert result is None
