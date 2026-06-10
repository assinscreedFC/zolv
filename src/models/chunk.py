"""Modèle SQLAlchemy Chunk — fragment de document avec vecteur d'embedding (INGEST-03).

La colonne `vector` est Vector(1024) (bge-m3, D-03).
La clé étrangère ondelete="CASCADE" garantit pas de chunks orphelins (T-2-04, D-11).
"""
from __future__ import annotations

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import ARRAY, ForeignKey, Integer, Text, func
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

    document: Mapped[Document] = relationship(  # type: ignore[name-defined]
        "Document",
        back_populates="chunks",
    )
