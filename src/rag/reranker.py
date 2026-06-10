"""Reranker via Infinity /rerank — RAG-02, D-05/D-06.

Appel httpx asynchrone direct sur Infinity (pas via LiteLLM — évite un hop
réseau, Pattern 5 RESEARCH.md). Le score retourné est le relevance_score du
cross-encoder — PAS le score RRF (Pitfall 7 RESEARCH.md).
"""
from __future__ import annotations

import httpx

from src.config import settings
from src.rag.models import RankedPassage


async def rerank(
    query: str,
    passages: list[dict],
    model: str,
    top_n: int = 5,
    base_url: str | None = None,
) -> list[RankedPassage]:
    """Reranke les passages via Infinity /rerank (bge-reranker-v2-m3).

    Args:
        query: Requête utilisateur.
        passages: Liste de dicts portant les champs RankedPassage + "text".
        model: Modèle de rerank (ex. "BAAI/bge-reranker-v2-m3").
        top_n: Nombre maximum de résultats à retourner.
        base_url: URL de base Infinity (défaut : settings.RERANK_BASE_URL).

    Returns:
        list[RankedPassage] — triés par relevance_score décroissant.

    Raises:
        httpx.HTTPStatusError: Si Infinity retourne un code d'erreur HTTP.
    """
    effective_base_url = base_url or settings.RERANK_BASE_URL
    url = f"{effective_base_url}/rerank"

    payload = {
        "model": model,
        "query": query,
        "documents": [p["text"] for p in passages],
        "top_n": top_n,
        "return_documents": False,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()

    data = resp.json()

    results: list[RankedPassage] = []
    for item in data["results"]:
        idx = item["index"]
        p = passages[idx]
        results.append(
            RankedPassage(
                text=p["text"],
                score=item["relevance_score"],
                document_id=p["document_id"],
                title=p.get("title"),
                source_url=p.get("source_url"),
                filename=p.get("filename"),
                page_no=p.get("page_no"),
                headings=p.get("headings"),
                chunk_index=p["chunk_index"],
            )
        )

    return sorted(results, key=lambda r: r.score, reverse=True)
