"""Tests d'intégration pour le retriever lexical (Postgres FTS config french) — RAG-01.

RED Wave 0 : src/rag/retriever_lexical.py n'existe pas encore → ces tests échouent à l'import.

Nécessite un Postgres de test avec pgvector + migration 0003 appliquée.
La colonne search_vector doit exister (Computed STORED par Postgres).
"""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.rag.retriever_lexical import lexical_retrieve


@pytest.mark.asyncio
async def test_lexical_retrieve_french_fts(seeded_session: AsyncSession) -> None:
    """lexical_retrieve retourne des chunks dont le texte contient le mot recherché.

    Scénario : recherche "commande" — présent dans plusieurs chunks seedés.
    Attendu : au moins 1 résultat, chaque résultat est (Chunk, Document).
    """
    results = await lexical_retrieve(seeded_session, "commande", top_k=10)

    assert len(results) >= 1, (
        "lexical_retrieve doit retourner au moins 1 résultat pour 'commande' "
        "(terme présent dans les chunks seedés)"
    )

    from src.models.chunk import Chunk
    from src.models.document import Document

    for row in results:
        chunk, doc = row
        assert isinstance(chunk, Chunk), f"Premier élément doit être Chunk, got {type(chunk)}"
        assert isinstance(doc, Document), f"Second élément doit être Document, got {type(doc)}"
        assert chunk.document_id == doc.id, "chunk.document_id doit correspondre à doc.id"


@pytest.mark.asyncio
async def test_lexical_retrieve_no_results_for_unknown_term(seeded_session: AsyncSession) -> None:
    """lexical_retrieve retourne une liste vide pour un terme absent des chunks."""
    results = await lexical_retrieve(seeded_session, "xyzabcdef123nonexistent", top_k=10)
    assert results == [], (
        "lexical_retrieve doit retourner [] pour un terme absent du corpus"
    )


@pytest.mark.asyncio
async def test_lexical_retrieve_respects_topk(seeded_session: AsyncSession) -> None:
    """lexical_retrieve respecte le top_k même si plus de résultats existent."""
    # "de" est un mot très courant dans les textes FR seedés
    results = await lexical_retrieve(seeded_session, "remboursement retour", top_k=2)
    assert len(results) <= 2, "lexical_retrieve doit respecter top_k=2"
