"""Router admin dashboard — GET /admin/stats + GET /admin/conversations (DASH-01, DASH-02).

Expose les KPIs d'exploitation (taux de résolution, escalades) et la liste paginée
de toutes les conversations. Protégé par X-Admin-Key (T-06-01).

Sécurité :
- Auth X-Admin-Key timing-safe via require_admin_key (T-06-01).
- page_size cappé à PAGE_SIZE_MAX=100 (T-06-02 DoS).
- period validé par regex allowlist (T-06-03 Tampering).
- status validé par regex allowlist (T-06-04 Tampering).
- Seuls des compteurs agrégés retournés par /stats — zéro PII (T-06-05).
- Les conversations channel='eval' exclues des DEUX endpoints (T-06-07).
- PII (preview) jamais loggé (T-06-06 accepté — derrière auth admin).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select

from src.db import async_session_factory
from src.models.conversation import Conversation
from src.models.message import Message
from src.routers.admin_auth import require_admin_key

# Borne DoS sur page_size (T-06-02) — défense en profondeur même si Query le=100 borne déjà
PAGE_SIZE_MAX = 100

router = APIRouter(
    prefix="/admin",
    tags=["dashboard"],
    dependencies=[Depends(require_admin_key)],
)


@router.get("/stats")
async def get_stats(
    period: str = Query("7d", pattern="^(7d|30d|all)$"),
) -> dict:
    """Retourne les KPIs d'exploitation sur la période demandée.

    - total : nombre de conversations (channel != eval)
    - resolution_rate : (auto_sent + resolved) / total * 100, arrondi à 1 décimale
    - escalated_count : nombre de conversations avec status=escalated
    - period : période demandée (7d | 30d | all)

    T-06-07 : filtre channel != 'eval' appliqué en premier sur la requête agg.
    T-06-03 : period validé par regex allowlist.
    """
    now = datetime.now(tz=timezone.utc)
    cutoff: datetime | None = None
    if period == "7d":
        cutoff = now - timedelta(days=7)
    elif period == "30d":
        cutoff = now - timedelta(days=30)
    # "all" → cutoff=None

    async with async_session_factory() as session:
        q = (
            select(
                func.count().label("total"),
                func.count(
                    case((Conversation.status.in_(["auto_sent", "resolved"]), 1))
                ).label("resolved_count"),
                func.count(
                    case((Conversation.status == "escalated", 1))
                ).label("escalated_count"),
            )
            .select_from(Conversation)
            # T-06-07 : PREMIER filtre — exclure les conversations d'évaluation
            .where(Conversation.channel != "eval")
        )

        if cutoff is not None:
            q = q.where(Conversation.created_at >= cutoff)

        row = (await session.execute(q)).one()

    total = row.total or 0
    resolution_rate = (
        round(row.resolved_count / total * 100, 1) if total > 0 else 0.0
    )

    return {
        "total": total,
        "resolution_rate": resolution_rate,
        "escalated_count": row.escalated_count,
        "period": period,
    }


@router.get("/conversations")
async def list_conversations(
    status: str | None = Query(
        None, pattern="^(open|auto_sent|escalated|resolved)$"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict:
    """Liste paginée de toutes les conversations (hors channel=eval).

    - items : liste de {id, status, created_at, preview} triés created_at DESC
    - total : COUNT total filtré (channel != eval + status optionnel)
    - page, page_size, total_pages : pagination offset

    T-06-07 : filtre channel != 'eval' PREMIER filtre sur count_q ET fetch_q.
    T-06-02 : page_size cappé à PAGE_SIZE_MAX même si Query le=100 borne déjà.
    """
    # Défense en profondeur : on capppe même si Query le=100 devrait déjà bloquer
    page_size = min(page_size, PAGE_SIZE_MAX)
    offset = (page - 1) * page_size

    async with async_session_factory() as session:
        # count_q — T-06-07 : channel != 'eval' en PREMIER filtre
        count_q = (
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.channel != "eval")
        )
        if status:
            count_q = count_q.where(Conversation.status == status)

        total: int = (await session.execute(count_q)).scalar_one()

        # fetch_q — T-06-07 : channel != 'eval' en PREMIER filtre
        q = (
            select(Conversation)
            .where(Conversation.channel != "eval")
            .order_by(Conversation.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        if status:
            q = q.where(Conversation.status == status)

        convs = (await session.execute(q)).scalars().all()

        # Preview : premier message user de chaque conversation (N+1 acceptable v0)
        # PII jamais loggé (T-06-06)
        items = []
        for c in convs:
            first_msg_result = await session.execute(
                select(Message)
                .where(
                    Message.conversation_id == c.id,
                    Message.role == "user",
                )
                .order_by(Message.created_at.asc())
                .limit(1)
            )
            first_msg = first_msg_result.scalars().first()
            items.append(
                {
                    "id": str(c.id),
                    "status": c.status,
                    "created_at": c.created_at.isoformat(),
                    "preview": (first_msg.content[:100] if first_msg else None),
                }
            )

    total_pages = max(1, (total + page_size - 1) // page_size)

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }
