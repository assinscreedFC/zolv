"""Modèle SQLAlchemy Document — entrée de la base de connaissance (INGEST-03).

Porte le statut du pipeline (pending/processing/indexed/failed) et
l'identité source (URL pour crawl, filename+hash pour upload).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models import Base


class Document(Base):
    """Table `documents` — représente une source ingérée dans la KB."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "crawl" | "upload"
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)  # SHA-256
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending/processing/indexed/failed — D-08
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    # Relation 1→N avec cascade — supprimer un document supprime ses chunks (D-11, T-2-04)
    chunks: Mapped[list[Chunk]] = relationship(  # type: ignore[name-defined]
        "Chunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )
