"""Pipeline RAG complet — orchestration D-04.

Flux : embed_query → vector_retrieve + lexical_retrieve (séquentiel) →
reciprocal_rank_fusion → rerank → list[RankedPassage].

L'ordre est séquentiel sur la même session SQLAlchemy (asyncio.gather non sûr
sur une session partagée — chaque awaitable risquerait d'interleaver les
transactions).
"""
from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.rag.embedder import embed_query
from src.rag.fusion import reciprocal_rank_fusion
from src.rag.models import RankedPassage
from src.rag.reranker import rerank
from src.rag.retriever_lexical import lexical_retrieve
from src.rag.retriever_vector import vector_retrieve

logger = logging.getLogger(__name__)


def _passage_to_ranked(p: dict, score: float) -> RankedPassage:
    """Construit un RankedPassage depuis un dict passage (fallback sans rerank)."""
    return RankedPassage(
        text=p["text"],
        score=score,
        document_id=p["document_id"],
        title=p["title"],
        source_url=p["source_url"],
        filename=p["filename"],
        page_no=p["page_no"],
        headings=p["headings"],
        chunk_index=p["chunk_index"],
    )


async def retrieve(
    session: AsyncSession,
    query: str,
    top_k: int = 20,
    top_n: int = 5,
    ef_search: int = 40,
    rrf_k: int = 60,
) -> list[RankedPassage]:
    """Orchestre le pipeline RAG hybride complet (D-04).

    Étapes :
    1. embed_query — vecteur 1024 dims via LiteLLM/bge-m3.
    2. vector_retrieve — cosine HNSW pgvector, top_k candidats.
    3. lexical_retrieve — FTS french, top_k candidats.
    4. reciprocal_rank_fusion — combinaison RRF k=60, liste dédupliquée.
    5. rerank — cross-encoder Infinity, top_n passages rerankés.

    Args:
        session: Session SQLAlchemy async (doit être dans une transaction).
        query: Requête texte libre de l'utilisateur.
        top_k: Nombre de candidats à récupérer par retriever (défaut 20).
        top_n: Nombre de passages finaux après rerank (défaut 5).
        ef_search: Paramètre HNSW ef_search pour le retriever vectoriel (défaut 40).
        rrf_k: Constante RRF Robertson 2009 (défaut 60).

    Returns:
        list[RankedPassage] — au plus top_n passages triés par relevance_score
        décroissant. Retourne [] si aucun résultat trouvé.
    """
    # Étape 1 — embedding de la requête
    query_vector: list[float] = await embed_query(query)

    # Étape 2 — récupération vectorielle (séquentielle sur la même session)
    vec_rows = await vector_retrieve(session, query_vector, top_k, ef_search)

    # Étape 3 — récupération lexicale
    lex_rows = await lexical_retrieve(session, query, top_k)

    # Étape 4 — RRF fusion
    vec_ids: list[UUID] = [chunk.id for chunk, _doc in vec_rows]
    lex_ids: list[UUID] = [chunk.id for chunk, _doc in lex_rows]
    fused_ids = reciprocal_rank_fusion(vec_ids, lex_ids, k=rrf_k)

    # Construire l'index de chunks dédupliqués
    chunk_index: dict[UUID, tuple] = {}
    for chunk, doc in vec_rows:
        chunk_index[chunk.id] = (chunk, doc)
    for chunk, doc in lex_rows:
        if chunk.id not in chunk_index:
            chunk_index[chunk.id] = (chunk, doc)

    # Assembler les passages dans l'ordre RRF (limité à top_k*2 candidats)
    max_candidates = top_k * 2
    passages: list[dict] = []
    for uid in fused_ids[:max_candidates]:
        if uid not in chunk_index:
            continue
        chunk, doc = chunk_index[uid]
        passages.append(
            {
                "id": str(chunk.id),
                "text": chunk.text,
                "document_id": doc.id,
                "title": doc.title,
                "source_url": doc.source_url,
                "filename": doc.filename,
                "page_no": chunk.page_no,
                "headings": chunk.headings,
                "chunk_index": chunk.chunk_index,
            }
        )

    # Cas dégénéré — aucun résultat, retourner immédiatement sans appeler le reranker
    if not passages:
        return []

    # Étape 5 — rerank via Infinity cross-encoder.
    # Tolérant : si le rerank est désactivé (RERANK_ENABLED=false, ex. déploiement
    # 1-modèle sans reranker) ou indisponible, on retombe sur l'ordre RRF avec un
    # score synthétique décroissant — le pipeline reste fonctionnel (dégradé).
    if settings.RERANK_ENABLED:
        try:
            return await rerank(
                query,
                passages,
                model=settings.RERANK_MODEL,
                top_n=top_n,
            )
        except Exception:
            logger.warning("rerank indisponible — fallback ordre RRF", exc_info=True)

    n = len(passages)
    return [
        _passage_to_ranked(p, score=1.0 - i / n)
        for i, p in enumerate(passages[:top_n])
    ]
