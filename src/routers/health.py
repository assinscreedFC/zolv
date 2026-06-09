from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import redis.asyncio as aioredis
from sqlalchemy import text

from src.config import settings
from src.db import engine

router = APIRouter()


@router.get("/healthz", status_code=status.HTTP_200_OK)
async def liveness():
    """Shallow: process vivant. Répond immédiatement (D-08)."""
    return {"status": "ok"}


@router.get("/readyz")
async def readiness():
    """Deep: ping Postgres + Redis. Utilisé par depends_on compose (D-08, D-09)."""
    checks: dict[str, str] = {}

    # Postgres — via engine async SQLAlchemy
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as e:
        checks["postgres"] = f"error: {e}"

    # Redis
    try:
        r = aioredis.from_url(str(settings.REDIS_URL))
        await r.ping()
        await r.aclose()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e}"

    all_ok = all(v == "ok" for v in checks.values())
    code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        content={"status": "ready" if all_ok else "not_ready", **checks},
        status_code=code,
    )
