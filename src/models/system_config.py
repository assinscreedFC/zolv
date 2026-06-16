"""Modèle SQLAlchemy SystemConfig — configuration runtime single-row (LEARN-04).

Table single-row (id=1 toujours) stockant le seuil auto-send recalibré par EWMA.
Le helper get_auto_send_threshold fait un SELECT frais à chaque appel — zéro cache.
Rechargement à chaud sans redémarrage FastAPI ni du worker Arq.

Sécurité (T-12-03) : aucun endpoint n'expose une écriture directe.
Le seul writer en production est le job de recalibration (Plan 03, cron nightly).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class SystemConfig(Base):
    """Table `system_config` — configuration runtime Zolv (single-row, id=1)."""

    __tablename__ = "system_config"

    # Toujours 1 — contrainte applicative (seed migration id=1, upsert en recalib)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    # Seuil auto-send recalibré par EWMA (LEARN-03/04), clampé [0.70, 0.95]
    auto_send_threshold: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.85
    )
    # Mis à jour automatiquement à chaque write du job recalib
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, onupdate=func.now()
    )


async def get_auto_send_threshold(session: AsyncSession | None) -> float:
    """Retourne le seuil auto-send live depuis system_config (LEARN-04).

    Fait un SELECT frais à chaque appel — zéro cache mémoire (rechargement à chaud).
    Fallback sur settings.CONFIDENCE_THRESHOLD si la row est absente ou session=None.

    Args:
        session: Session SQLAlchemy async. None tolerated (tests unitaires / wrapper
                 transparent graph.py sans session).

    Returns:
        Seuil float dans [0.70, 0.95] ou settings.CONFIDENCE_THRESHOLD par défaut.
    """
    from src.config import settings

    if session is None:
        return settings.CONFIDENCE_THRESHOLD

    row = await session.get(SystemConfig, 1)
    if row is None:
        return settings.CONFIDENCE_THRESHOLD

    return row.auto_send_threshold
