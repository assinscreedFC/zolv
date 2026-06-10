"""Module RAG — Hybrid retrieval (vector + lexical + RRF + rerank).

Composants atomiques :
- models : RankedPassage (D-07)
- embedder : embed_query (wrapper embed_texts)
- retriever_vector : vector_retrieve (cosine HNSW pgvector)
- retriever_lexical : lexical_retrieve (FTS french)
- fusion : reciprocal_rank_fusion (RRF k=60)
- reranker : rerank (Infinity /rerank httpx)
- pipeline : retrieve (orchestration D-04)

Export public : retrieve + RankedPassage.
"""
from src.rag.models import RankedPassage
from src.rag.pipeline import retrieve

__all__ = ["retrieve", "RankedPassage"]
