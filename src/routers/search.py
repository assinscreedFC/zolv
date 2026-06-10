"""Router admin de recherche — endpoint POST /admin/search (D-08).

Protégé par X-Admin-Key timing-safe (D-13, T-03-09).
Bornes top_k/top_n anti-DoS (T-03-08, Security V5).
Appel direct du pipeline RAG (pas de logique métier dans le router — D-08).
"""
from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import async_session_factory
from src.rag.pipeline import retrieve
from src.routers.admin_auth import require_admin_key

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(require_admin_key)],
)


# ---------------------------------------------------------------------------
# Dépendance session DB
# ---------------------------------------------------------------------------


async def get_session():
    """Fournit une session DB scoped à la requête — commit ou rollback en sortie."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ---------------------------------------------------------------------------
# Schémas Pydantic
# ---------------------------------------------------------------------------


class SearchRequest(BaseModel):
    """Corps de la requête POST /admin/search."""

    query: str = Field(..., min_length=1)
    top_k: int = Field(default=20, ge=1, le=100)
    top_n: int = Field(default=5, ge=1, le=20)


class PassageResponse(BaseModel):
    """Passage reranké sérialisé — 9 champs D-07."""

    text: str
    score: float
    document_id: str
    title: Optional[str] = None
    source_url: Optional[str] = None
    filename: Optional[str] = None
    page_no: Optional[int] = None
    headings: Optional[list[str]] = None
    chunk_index: int

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------


@router.post("/search")
async def search(
    body: SearchRequest,
    session: AsyncSession = Depends(get_session),
) -> list[PassageResponse]:
    """Recherche hybride RAG — POST /admin/search (D-08).

    Appelle directement pipeline.retrieve() sans logique métier supplémentaire.
    Auth globale assurée par require_admin_key au niveau router (T-03-09).

    Args:
        body: SearchRequest (query + bornes top_k/top_n anti-DoS T-03-08).
        session: Session DB injectée.

    Returns:
        list[PassageResponse] — passages rerankés avec champs sources D-07.
    """
    passages = await retrieve(
        session=session,
        query=body.query,
        top_k=body.top_k,
        top_n=body.top_n,
    )
    return [
        PassageResponse(
            text=p.text,
            score=p.score,
            document_id=str(p.document_id),
            title=p.title,
            source_url=p.source_url,
            filename=p.filename,
            page_no=p.page_no,
            headings=p.headings,
            chunk_index=p.chunk_index,
        )
        for p in passages
    ]
