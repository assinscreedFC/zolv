"""Tests du router POST /admin/agent — thin wrapper sur run_agent.

RED Wave 1 : src/routers/admin_agent.py n'existe pas encore →
ces tests échouent à l'import ou au montage de la route (attendu).

Couvre :
- test_post_admin_agent_requires_key : 401 sans X-Admin-Key
- test_post_admin_agent_message_too_long : 422 si message > 2000 chars (DoS protection)
- test_post_admin_agent_happy_path : 200 + decision dans la réponse (mock run_agent)
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_post_admin_agent_requires_key(async_client) -> None:
    """Endpoint /admin/agent requiert X-Admin-Key — 401 si absent."""
    response = await async_client.post(
        "/admin/agent",
        json={"message": "Bonjour"},
    )
    assert response.status_code == 401, (
        f"Sans X-Admin-Key, attendu 401, got {response.status_code}"
    )


@pytest.mark.asyncio
async def test_post_admin_agent_message_too_long(async_client, admin_key) -> None:
    """Message > 2000 chars → 422 (protection DoS — pattern établi, RESEARCH Security)."""
    long_message = "A" * 2001
    response = await async_client.post(
        "/admin/agent",
        json={"message": long_message},
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 422, (
        f"Message trop long doit retourner 422, got {response.status_code}"
    )


@pytest.mark.asyncio
async def test_post_admin_agent_happy_path(async_client, admin_key) -> None:
    """POST /admin/agent avec clé valide + mock run_agent → 200 + decision."""
    mock_result = {
        "decision": "auto_sent",
        "draft": "Vous avez 30 jours pour retourner un article.",
        "confidence": 0.924,
        "citations": ["11111111-1111-1111-1111-111111111111:0"],
        "intent": "kb_question",
    }

    with patch("src.routers.admin_agent.run_agent", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = mock_result

        response = await async_client.post(
            "/admin/agent",
            json={"message": "Quel est le délai de retour ?"},
            headers={"X-Admin-Key": admin_key},
        )

    assert response.status_code == 200, (
        f"Happy path doit retourner 200, got {response.status_code}: {response.text}"
    )
    data = response.json()
    assert "decision" in data, f"Réponse doit contenir 'decision', got {data}"
    assert data["decision"] in ("auto_sent", "escalated")
