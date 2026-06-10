"""Modèle SQLAlchemy Chunk — fragment de document avec vecteur d'embedding (INGEST-03).

La colonne `vector` est Vector(1024) (bge-m3, D-03).
La clé étrangère ondelete="CASCADE" garantit pas de chunks orphelins (T-2-04, D-11).
La colonne `search_vector` est TSVECTOR GENERATED STORED — peuplée par Postgres (RAG-01).
"""
from __future__ import annotations

import uuid

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy import ARRAY, ForeignKey, Integer, Text, func
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models import Base


class Chunk(Base):
    """Table `chunks` — fragment de texte avec embedding vectoriel."""

    __tablename__ = "chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    headings: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    # Vector(1024) verrouillé — rejet DB si dim != 1024 (T-2-06, D-03)
    vector: Mapped[list[float] | None] = mapped_column(Vector(1024), nullable=True)

    # TSVECTOR générée STORED par Postgres (migration 0003, RAG-01)
    # Expression : setweight headings (B) + text (D), config 'french'::regconfig
    # Immutabilité (requise par colonne GENERATED) : ::regconfig = forme IMMUTABLE de
    # to_tsvector ; array_to_string (STABLE) enveloppé dans zolv_immutable_array_to_string
    # (helper IMMUTABLE créé par migration 0003). Doit rester identique à _TSVECTOR_EXPR.
    # Ne pas insérer manuellement — Postgres la maintient automatiquement
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR,
        sa.Computed(
            "setweight(to_tsvector('french'::regconfig, COALESCE(zolv_immutable_array_to_string(headings, ' '), '')), 'B') "
            "|| setweight(to_tsvector('french'::regconfig, COALESCE(text, '')), 'D')",
            persisted=True,
        ),
        nullable=True,
    )

    document: Mapped[Document] = relationship(  # type: ignore[name-defined]
        "Document",
        back_populates="chunks",
    )
