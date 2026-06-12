"""Tests GUARD-01/02/03 — garde-fous déterministes du nœud guardrail.

RED Wave 1 : src/agent/guardrails.py et src/agent/nodes/guardrail.py
n'existent pas encore → ces tests échouent à l'import (ModuleNotFoundError attendu).

Couvre :
- GUARD-01 : passages vides → confidence=0.0 + reason GUARD-01:no_passages
- GUARD-01 : top sigmoid(score) < RELEVANCE_FLOOR → escalade GUARD-01:low_relevance
- GUARD-02 : citations absentes → confidence=0.0 + reason GUARD-02:no_citations
- GUARD-02 : citations avec ID inconnu → confidence=0.0 GUARD-02:invalid_citations
- GUARD-03 : confidence = mean(sigmoid(score)) sur passages cités
"""
from __future__ import annotations

import math

import pytest

from src.agent.guardrails import compute_confidence, normalize_citation, sigmoid
from src.agent.nodes.guardrail import guardrail_node


# ---------------------------------------------------------------------------
# Tests fonctions pures guardrails.py
# ---------------------------------------------------------------------------

def test_sigmoid_bounds() -> None:
    """sigmoid(x) est dans [0, 1] pour tout x."""
    assert 0.0 < sigmoid(0.0) < 1.0
    assert sigmoid(100.0) > 0.99
    assert sigmoid(-100.0) < 0.01
    assert sigmoid(0.0) == pytest.approx(0.5)


def test_guard03_confidence_formula(mock_passages) -> None:
    """GUARD-03 : confidence = mean(sigmoid(score)) sur les passages cités.

    mock_passages scores : 2.5 → sigmoid≈0.924, 1.0 → sigmoid≈0.731.
    citations = [id_passage_0, id_passage_1] → mean(0.924, 0.731) ≈ 0.828.
    """
    doc_id = "11111111-1111-1111-1111-111111111111"
    citations = [f"{doc_id}:0", f"{doc_id}:1"]
    confidence = compute_confidence(mock_passages, citations)

    expected = (sigmoid(2.5) + sigmoid(1.0)) / 2
    assert confidence == pytest.approx(expected, abs=1e-6), (
        f"GUARD-03 : confidence attendu {expected:.4f}, got {confidence:.4f}"
    )


def test_compute_confidence_empty_citations(mock_passages) -> None:
    """GUARD-03 : citations vides → confidence = 0.0."""
    assert compute_confidence(mock_passages, []) == 0.0


def test_compute_confidence_empty_passages() -> None:
    """GUARD-03 : passages vides → confidence = 0.0."""
    assert compute_confidence([], ["some-id:0"]) == 0.0


def test_compute_confidence_unknown_citation_id(mock_passages) -> None:
    """GUARD-03 : citation avec ID inconnu → ignorée → 0.0 si aucune valide."""
    assert compute_confidence(mock_passages, ["unknown-id:99"]) == 0.0


# ---------------------------------------------------------------------------
# Tests nœud guardrail_node (async)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_guard01_no_passages() -> None:
    """GUARD-01 : passages vides → confidence=0.0, escalation_reason GUARD-01:no_passages."""
    state = {
        "message": "test",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": "kb_question",
        "passages": [],
        "draft": None,
        "citations": [],
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await guardrail_node(state)

    assert result["confidence"] == 0.0
    assert "GUARD-01" in result["escalation_reason"], (
        f"escalation_reason doit contenir GUARD-01, got {result['escalation_reason']!r}"
    )


@pytest.mark.asyncio
async def test_guard01_low_relevance(mock_passages) -> None:
    """GUARD-01 : sigmoid(top score) < RELEVANCE_FLOOR → escalade GUARD-01:low_relevance.

    mock_passages[2] a score=-3.0 → sigmoid(-3.0) ≈ 0.047 < RELEVANCE_FLOOR=0.30.
    On passe uniquement ce passage comme top passage.
    """
    from src.config import settings

    low_relevance_passage = [mock_passages[2]]  # score=-3.0, sigmoid≈0.047
    assert sigmoid(low_relevance_passage[0]["score"]) < settings.RELEVANCE_FLOOR, (
        "Le passage de test doit avoir sigmoid(score) < RELEVANCE_FLOOR pour ce test"
    )

    state = {
        "message": "test",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": "kb_question",
        "passages": low_relevance_passage,
        "draft": "Quelque chose",
        "citations": ["22222222-2222-2222-2222-222222222222:0"],
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await guardrail_node(state)

    assert result["confidence"] == 0.0
    assert "GUARD-01" in result["escalation_reason"]
    assert "low_relevance" in result["escalation_reason"]


@pytest.mark.asyncio
async def test_guard02_no_citations(mock_passages) -> None:
    """GUARD-02 : citations absentes → confidence=0.0, reason GUARD-02:no_citations."""
    state = {
        "message": "test",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": "kb_question",
        "passages": mock_passages,
        "draft": "Réponse sans citation.",
        "citations": [],
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await guardrail_node(state)

    assert result["confidence"] == 0.0
    assert "GUARD-02" in result["escalation_reason"]
    assert "no_citations" in result["escalation_reason"]


@pytest.mark.asyncio
async def test_guard02_invalid_citations(mock_passages) -> None:
    """GUARD-02 : citations avec ID inconnu → confidence=0.0, reason GUARD-02:invalid_citations."""
    state = {
        "message": "test",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": "kb_question",
        "passages": mock_passages,
        "draft": "Réponse avec mauvaise citation.",
        "citations": ["id-inconnu:99", "autre-id:0"],
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await guardrail_node(state)

    assert result["confidence"] == 0.0
    assert "GUARD-02" in result["escalation_reason"]
    assert "invalid_citations" in result["escalation_reason"]


@pytest.mark.asyncio
async def test_guard03_high_confidence_auto_sent(mock_passages) -> None:
    """GUARD-03 : passages bien pertinents + citations valides → confidence élevée."""
    doc_id = "11111111-1111-1111-1111-111111111111"
    # mock_passages[0] a score=2.5 → sigmoid≈0.924, mock_passages[1] score=1.0 → sigmoid≈0.731
    high_relevance_passages = mock_passages[:2]  # Les deux premiers (pertinents)

    state = {
        "message": "Quel est le délai de retour ?",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": "kb_question",
        "passages": high_relevance_passages,
        "draft": "Vous avez 30 jours pour retourner un article.",
        "citations": [f"{doc_id}:0"],
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await guardrail_node(state)

    assert result["confidence"] > 0.0
    expected_conf = sigmoid(2.5)  # Un seul passage cité
    assert result["confidence"] == pytest.approx(expected_conf, abs=1e-4)


# ---------------------------------------------------------------------------
# Tests normalize_citation (robustesse multi-LLM)
# ---------------------------------------------------------------------------

def test_normalize_citation_strips_id_prefix() -> None:
    """normalize_citation supprime le préfixe `id:` recopié par certains LLM."""
    assert normalize_citation("id:11111111-1111-1111-1111-111111111111:0") == \
           "11111111-1111-1111-1111-111111111111:0"


def test_normalize_citation_strips_id_prefix_with_space() -> None:
    """normalize_citation gère l'espace après `id:` (variante llama)."""
    assert normalize_citation("id: 11111111-1111-1111-1111-111111111111:0") == \
           "11111111-1111-1111-1111-111111111111:0"


def test_normalize_citation_case_insensitive() -> None:
    """normalize_citation est insensible à la casse du préfixe."""
    assert normalize_citation("ID:11111111-1111-1111-1111-111111111111:0") == \
           "11111111-1111-1111-1111-111111111111:0"


def test_normalize_citation_idempotent() -> None:
    """normalize_citation est idempotente — sans préfixe, retourne inchangé."""
    raw = "11111111-1111-1111-1111-111111111111:0"
    assert normalize_citation(raw) == raw


def test_normalize_citation_empty_string() -> None:
    """normalize_citation retourne chaîne vide sans erreur."""
    assert normalize_citation("") == ""


def test_compute_confidence_with_id_prefix(mock_passages) -> None:
    """compute_confidence reconnaît les citations préfixées `id:`."""
    doc_id = "11111111-1111-1111-1111-111111111111"
    prefixed = [f"id:{doc_id}:0"]
    normal = [f"{doc_id}:0"]
    assert compute_confidence(mock_passages, prefixed) == pytest.approx(
        compute_confidence(mock_passages, normal), abs=1e-9
    )


@pytest.mark.asyncio
async def test_guard02_prefixed_id_citations_accepted(mock_passages) -> None:
    """GUARD-02 : citations préfixées `id:` (llama-3.3-70b) → valides après normalisation.

    Régression bug prod : llama recopie `id:` → 0 citation valide → escalade incorrecte.
    Après fix : citations normalisées, confidence calculée, pas d'escalade.
    """
    doc_id = "11111111-1111-1111-1111-111111111111"
    high_relevance_passages = mock_passages[:2]

    state = {
        "message": "Quel est le délai de retour ?",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": "kb_question",
        "passages": high_relevance_passages,
        "draft": "Vous avez 30 jours pour retourner un article.",
        "citations": [f"id:{doc_id}:0"],  # Préfixe recopié par llama
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await guardrail_node(state)

    assert "escalation_reason" not in result or result.get("escalation_reason") is None, (
        f"Ne doit pas escalader pour citation préfixée id:, got: {result.get('escalation_reason')}"
    )
    assert result["confidence"] > 0.0, "confidence doit être > 0 avec citation valide normalisée"
    # Les citations retournées sont normalisées (sans préfixe)
    assert result["citations"] == [f"{doc_id}:0"], (
        f"Citations retournées doivent être normalisées, got: {result.get('citations')}"
    )
