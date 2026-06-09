"""Tests endpoints /healthz (liveness) et /readyz (readiness) — D-08, D-09."""
import pytest


async def test_liveness(async_client):
    """GET /healthz retourne 200 et body {"status": "ok"} (shallow, aucun I/O)."""
    response = await async_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_degraded(async_client):
    """GET /readyz sans Postgres/Redis joignables retourne 503 avec clés postgres et redis."""
    response = await async_client.get("/readyz")
    assert response.status_code == 503
    body = response.json()
    assert "postgres" in body
    assert "redis" in body
