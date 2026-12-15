"""Tests endpoints /healthz (liveness) et /readyz (readiness) — D-08, D-09."""
from unittest.mock import AsyncMock, MagicMock, patch



async def test_liveness(async_client):
    """GET /healthz retourne 200 et body {"status": "ok"} (shallow, aucun I/O)."""
    response = await async_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_degraded(async_client):
    """GET /readyz sans Postgres/Redis joignables retourne 503 avec clés postgres et redis."""
    broken_engine = MagicMock()
    broken_engine.connect.side_effect = OSError("postgres injoignable")
    broken_redis = MagicMock()
    broken_redis.ping = AsyncMock(side_effect=OSError("redis injoignable"))
    broken_redis.aclose = AsyncMock()

    with (
        patch("src.routers.health.engine", broken_engine),
        patch("src.routers.health.aioredis.from_url", return_value=broken_redis),
    ):
        response = await async_client.get("/readyz")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["postgres"].startswith("error")
    assert body["redis"].startswith("error")


async def test_readiness_ok(async_client):
    """GET /readyz avec Postgres et Redis joignables (services de test) retourne 200."""
    response = await async_client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "postgres": "ok", "redis": "ok"}
