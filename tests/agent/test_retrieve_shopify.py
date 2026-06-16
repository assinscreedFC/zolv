"""Tests d'intégration du hook d'enrichissement Shopify dans retrieve_node (Phase 11).

Couvre :
- Enrichissement prépendu pour intent order_status
- Enrichissement prépendu pour intent return
- Aucun appel Shopify pour intent kb_question (pas d'egress inutile)
- Aucun appel Shopify pour intent other
- Fallback RAG-only si fetch_order_facts retourne None (SHOP-04)
- Aucune propagation d'exception depuis fetch_order_facts (SHOP-04 defense-in-depth)
- Retour dict contient uniquement la clé "passages" (SHOP-03, pas de PII en state)

Pattern de patch : src.agent.nodes.retrieve.fetch_order_facts et
src.agent.nodes.retrieve.rag_retrieve — les noms doivent être importables dans
retrieve.py pour que les monkeypatches fonctionnent une fois le hook implémenté.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest

from src.rag.models import RankedPassage

# ---------------------------------------------------------------------------
# Données de test
# ---------------------------------------------------------------------------

_FAKE_DOC_ID = uuid.UUID("33333333-3333-3333-3333-333333333333")

_FAKE_FACTS: dict = {
    "order_name": "#1001",
    "processed_at": "2026-06-10T00:00:00Z",
    "fulfillment_status": "FULFILLED",
    "tracking_company": "DHL",
    "tracking_number": "123",
    "tracking_url": None,
    "return_status": "NO_RETURN",
    "return_eligible": True,
    "currency": "EUR",
    "total_amount": "49.90",
}

_FAKE_PASSAGES_RAW = [
    RankedPassage(
        text="Politique de retour : 30 jours.",
        score=1.0,
        document_id=_FAKE_DOC_ID,
        title="FAQ Retours",
        source_url=None,
        filename=None,
        page_no=1,
        headings=None,
        chunk_index=0,
    ),
]


def _make_state(intent: str) -> dict:
    """Construit un AgentState minimal pour les tests."""
    return {
        "message": "Statut de ma commande #1001 customer@example.com",
        "intent": intent,
        "conversation_id": uuid.uuid4(),
        "passages": None,
        "draft": None,
        "citations": None,
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enrichment_prepended_for_order_status(monkeypatch: pytest.MonkeyPatch) -> None:
    """intent=order_status → Shopify passage en passages[0] suivi des passages RAG."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(return_value=_FAKE_FACTS)

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("order_status")
    result = await retrieve_node(state, session=AsyncMock())

    passages = result["passages"]
    # Shopify passage doit être en tête
    assert passages[0]["id"] == "shopify:order"
    assert passages[0]["score"] == 3.0
    # Les passages RAG suivent
    assert len(passages) == 1 + len(_FAKE_PASSAGES_RAW)
    # fetch_order_facts appelé une fois
    mock_fetch.assert_awaited_once()


@pytest.mark.asyncio
async def test_enrichment_prepended_for_return(monkeypatch: pytest.MonkeyPatch) -> None:
    """intent=return → Shopify passage en passages[0] suivi des passages RAG."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(return_value=_FAKE_FACTS)

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("return")
    result = await retrieve_node(state, session=AsyncMock())

    passages = result["passages"]
    assert passages[0]["id"] == "shopify:order"
    assert passages[0]["score"] == 3.0
    assert len(passages) == 1 + len(_FAKE_PASSAGES_RAW)
    mock_fetch.assert_awaited_once()


@pytest.mark.asyncio
async def test_no_enrichment_for_kb_question(monkeypatch: pytest.MonkeyPatch) -> None:
    """intent=kb_question → fetch_order_facts n'est jamais appelé, pas de passage Shopify."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(return_value=_FAKE_FACTS)

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("kb_question")
    result = await retrieve_node(state, session=AsyncMock())

    passages = result["passages"]
    # Aucun passage Shopify
    shopify_passages = [p for p in passages if p.get("id") == "shopify:order"]
    assert shopify_passages == []
    # fetch_order_facts jamais appelé
    assert mock_fetch.await_count == 0


@pytest.mark.asyncio
async def test_no_enrichment_for_smalltalk_or_other(monkeypatch: pytest.MonkeyPatch) -> None:
    """intent=other → fetch_order_facts n'est jamais appelé, pas de passage Shopify."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(return_value=_FAKE_FACTS)

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("other")
    result = await retrieve_node(state, session=AsyncMock())

    passages = result["passages"]
    shopify_passages = [p for p in passages if p.get("id") == "shopify:order"]
    assert shopify_passages == []
    assert mock_fetch.await_count == 0


@pytest.mark.asyncio
async def test_fallback_when_fetch_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """fetch_order_facts retourne None → fallback RAG-only, aucune exception (SHOP-04)."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(return_value=None)

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("order_status")
    result = await retrieve_node(state, session=AsyncMock())

    passages = result["passages"]
    # Uniquement les passages RAG — aucun passage Shopify
    shopify_passages = [p for p in passages if p.get("id") == "shopify:order"]
    assert shopify_passages == []
    assert len(passages) == len(_FAKE_PASSAGES_RAW)
    # fetch_order_facts bien appelé (SHOP-04 : c'est le retour None qui provoque le fallback)
    mock_fetch.assert_awaited_once()


@pytest.mark.asyncio
async def test_fetch_exception_does_not_propagate(monkeypatch: pytest.MonkeyPatch) -> None:
    """fetch_order_facts lève RuntimeError → fallback RAG-only, aucune propagation (SHOP-04)."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(side_effect=RuntimeError("Shopify down"))

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("order_status")
    # Ne doit pas lever
    result = await retrieve_node(state, session=AsyncMock())

    passages = result["passages"]
    shopify_passages = [p for p in passages if p.get("id") == "shopify:order"]
    assert shopify_passages == []
    assert len(passages) == len(_FAKE_PASSAGES_RAW)


@pytest.mark.asyncio
async def test_return_dict_has_only_passages_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le retour de retrieve_node contient exactement la clé 'passages' — pas de PII (SHOP-03)."""
    mock_rag = AsyncMock(return_value=_FAKE_PASSAGES_RAW)
    mock_fetch = AsyncMock(return_value=_FAKE_FACTS)

    monkeypatch.setattr("src.agent.nodes.retrieve.rag_retrieve", mock_rag)
    monkeypatch.setattr("src.agent.nodes.retrieve.fetch_order_facts", mock_fetch)

    from src.agent.nodes.retrieve import retrieve_node

    state = _make_state("order_status")
    result = await retrieve_node(state, session=AsyncMock())

    assert set(result.keys()) == {"passages"}
