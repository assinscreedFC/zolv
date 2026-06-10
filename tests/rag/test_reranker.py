"""Tests d'intégration pour le reranker (bge-reranker-v2-m3 via Infinity) — RAG-02.

RED Wave 0 : src/rag/reranker.py n'existe pas encore → ces tests échouent à l'import.

Choix d'implémentation : Infinity n'est pas disponible en CI (pas de container Docker
dans le runner de test). On utilise pytest-httpx (httpx_mock, déjà dans les deps)
pour stubber la réponse POST /rerank avec le shape exact retourné par Infinity :
    {"results": [{"index": int, "relevance_score": float}]}
Ce choix est documenté ici et n'affecte pas les tests e2e (stack complète docker).
"""
from __future__ import annotations

import pytest
from pytest_httpx import HTTPXMock

from src.rag.reranker import rerank


@pytest.mark.asyncio
async def test_rerank_returns_topn_sorted(httpx_mock: HTTPXMock) -> None:
    """rerank retourne top_n passages triés par relevance_score décroissant.

    Stub httpx : simule la réponse Infinity /rerank avec 3 passages, scores variés.
    Attendu : résultats triés par score décroissant, longueur == top_n.
    """
    # Stub Infinity /rerank — shape exact documenté Pattern 5 RESEARCH.md
    httpx_mock.add_response(
        method="POST",
        url="http://embeddings:7997/rerank",
        json={
            "results": [
                {"index": 2, "relevance_score": 0.92},
                {"index": 0, "relevance_score": 0.87},
                {"index": 1, "relevance_score": 0.45},
            ]
        },
    )

    passages = [
        {
            "text": "Notre service client est disponible du lundi au vendredi.",
            "document_id": "00000000-0000-0000-0000-000000000001",
            "title": "FAQ",
            "source_url": "https://example.com/faq",
            "filename": None,
            "page_no": None,
            "headings": ["Contact"],
            "chunk_index": 3,
        },
        {
            "text": "Délai de livraison standard : entre 3 et 5 jours ouvrés.",
            "document_id": "00000000-0000-0000-0000-000000000001",
            "title": "FAQ",
            "source_url": "https://example.com/faq",
            "filename": None,
            "page_no": None,
            "headings": ["Livraison"],
            "chunk_index": 1,
        },
        {
            "text": "Vous disposez de 30 jours pour retourner un article.",
            "document_id": "00000000-0000-0000-0000-000000000002",
            "title": "Politique de retours",
            "source_url": None,
            "filename": "politique-retours.pdf",
            "page_no": 1,
            "headings": ["Délai de retour"],
            "chunk_index": 0,
        },
    ]

    results = await rerank(
        query="délai de retour article",
        passages=passages,
        model="BAAI/bge-reranker-v2-m3",
        top_n=3,
    )

    assert len(results) == 3, f"rerank doit retourner top_n=3 résultats, got {len(results)}"

    # Tri décroissant par score (relevance_score du reranker — Pitfall 7 RESEARCH.md)
    for i in range(len(results) - 1):
        assert results[i].score >= results[i + 1].score, (
            f"Résultats doivent être triés par score décroissant : "
            f"results[{i}].score={results[i].score} < results[{i+1}].score={results[i+1].score}"
        )

    # Le meilleur résultat selon le stub est l'index 2 (score 0.92)
    assert results[0].score == pytest.approx(0.92), (
        f"Meilleur score attendu 0.92, got {results[0].score}"
    )
    assert results[0].text == passages[2]["text"], (
        "Le passage avec score 0.92 est à l'index 2 dans la liste originale"
    )


@pytest.mark.asyncio
async def test_rerank_topn_limits_results(httpx_mock: HTTPXMock) -> None:
    """rerank respecte top_n même quand Infinity retourne moins de résultats."""
    httpx_mock.add_response(
        method="POST",
        url="http://embeddings:7997/rerank",
        json={
            "results": [
                {"index": 0, "relevance_score": 0.75},
            ]
        },
    )

    passages = [
        {
            "text": "Un seul passage disponible.",
            "document_id": "00000000-0000-0000-0000-000000000001",
            "title": "Doc",
            "source_url": None,
            "filename": "doc.pdf",
            "page_no": 1,
            "headings": [],
            "chunk_index": 0,
        }
    ]

    results = await rerank(
        query="passage",
        passages=passages,
        model="BAAI/bge-reranker-v2-m3",
        top_n=5,
    )

    assert len(results) == 1, "rerank doit retourner le nombre réel de résultats retournés par Infinity"
    assert results[0].score == pytest.approx(0.75)
