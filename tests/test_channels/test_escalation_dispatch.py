"""Tests escalation dispatch (CHAN-13) — reverse lookup + non-fatal inbox dispatch.

Wave 0 RED: get_conversation_origin absent + dispatch absent → tous ces tests FAIL initialement.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Unit tests for get_conversation_origin reverse lookup
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reverse_lookup_returns_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_conversation_origin(session, conv_id) returns (channel, external_id) for a mapped row."""
    from src.channels._db import get_conversation_origin
    from src.models.channel_id import ChannelIdMapping

    conversation_id = uuid.uuid4()
    fake_row = MagicMock(spec=ChannelIdMapping)
    fake_row.channel = "slack"
    fake_row.external_id = "C1:1.0"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = fake_row

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    result = await get_conversation_origin(mock_session, conversation_id)
    assert result == ("slack", "C1:1.0")


@pytest.mark.asyncio
async def test_reverse_lookup_none_when_unmapped(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_conversation_origin returns None when no channel_ids row exists."""
    from src.channels._db import get_conversation_origin

    conversation_id = uuid.uuid4()

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    result = await get_conversation_origin(mock_session, conversation_id)
    assert result is None


# ---------------------------------------------------------------------------
# Router dispatch tests — use async_client + monkeypatch
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_escalation_dispatch_calls_origin_adapter(
    async_client,
    admin_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /admin/inbox/{id}/reply dispatches to origin adapter.send_reply after commit."""
    import src.routers.admin_inbox as inbox_mod
    from src.channels import registry as channel_registry

    conversation_id = uuid.uuid4()

    # Patch session factory to avoid real DB
    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_conv = MagicMock()
    mock_session.get = AsyncMock(return_value=mock_conv)
    mock_session.add = MagicMock()
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value = mock_session
    monkeypatch.setattr(inbox_mod, "async_session_factory", mock_factory)

    # Patch get_conversation_origin to return a slack origin
    monkeypatch.setattr(
        inbox_mod,
        "get_conversation_origin",
        AsyncMock(return_value=("slack", "C1:1.0")),
    )

    # Fake adapter with AsyncMock send_reply
    fake_adapter = MagicMock()
    fake_adapter.send_reply = AsyncMock()
    monkeypatch.setattr(channel_registry, "get", lambda name: fake_adapter if name == "slack" else None)

    response = await async_client.post(
        f"/admin/inbox/{conversation_id}/reply",
        json={"content": "Hello from operator"},
        headers={"X-Admin-Key": admin_key},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "resolved"}
    fake_adapter.send_reply.assert_awaited_once_with("C1:1.0", "Hello from operator", [])


@pytest.mark.asyncio
async def test_no_origin_skips_gracefully(
    async_client,
    admin_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST reply with no channel_ids row (widget/admin conversation) returns resolved without error."""
    import src.routers.admin_inbox as inbox_mod

    conversation_id = uuid.uuid4()

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_conv = MagicMock()
    mock_session.get = AsyncMock(return_value=mock_conv)
    mock_session.add = MagicMock()
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value = mock_session
    monkeypatch.setattr(inbox_mod, "async_session_factory", mock_factory)

    # No origin (widget conversation)
    monkeypatch.setattr(
        inbox_mod,
        "get_conversation_origin",
        AsyncMock(return_value=None),
    )

    response = await async_client.post(
        f"/admin/inbox/{conversation_id}/reply",
        json={"content": "Admin reply to widget conv"},
        headers={"X-Admin-Key": admin_key},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "resolved"}


@pytest.mark.asyncio
async def test_dispatch_failure_is_non_fatal(
    async_client,
    admin_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Channel adapter send_reply raising RuntimeError must NOT 500 the inbox reply (non-fatal)."""
    import src.routers.admin_inbox as inbox_mod
    from src.channels import registry as channel_registry

    conversation_id = uuid.uuid4()

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_conv = MagicMock()
    mock_session.get = AsyncMock(return_value=mock_conv)
    mock_session.add = MagicMock()
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value = mock_session
    monkeypatch.setattr(inbox_mod, "async_session_factory", mock_factory)

    # Origin exists
    monkeypatch.setattr(
        inbox_mod,
        "get_conversation_origin",
        AsyncMock(return_value=("slack", "C1:1.0")),
    )

    # Adapter raises RuntimeError (channel offline)
    fake_adapter = MagicMock()
    fake_adapter.send_reply = AsyncMock(side_effect=RuntimeError("offline"))
    monkeypatch.setattr(channel_registry, "get", lambda name: fake_adapter)

    response = await async_client.post(
        f"/admin/inbox/{conversation_id}/reply",
        json={"content": "Human reply"},
        headers={"X-Admin-Key": admin_key},
    )

    # Must still return resolved — non-fatal
    assert response.status_code == 200
    assert response.json() == {"status": "resolved"}


@pytest.mark.asyncio
async def test_dispatch_unknown_channel_skips_gracefully(
    async_client,
    admin_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Origin channel not in registry (adapter=None) is silently skipped — still resolved."""
    import src.routers.admin_inbox as inbox_mod
    from src.channels import registry as channel_registry

    conversation_id = uuid.uuid4()

    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_conv = MagicMock()
    mock_session.get = AsyncMock(return_value=mock_conv)
    mock_session.add = MagicMock()
    mock_session.execute = AsyncMock()
    mock_session.commit = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value = mock_session
    monkeypatch.setattr(inbox_mod, "async_session_factory", mock_factory)

    # Origin exists but adapter not registered
    monkeypatch.setattr(
        inbox_mod,
        "get_conversation_origin",
        AsyncMock(return_value=("unknown_channel", "ext123")),
    )
    monkeypatch.setattr(channel_registry, "get", lambda name: None)

    response = await async_client.post(
        f"/admin/inbox/{conversation_id}/reply",
        json={"content": "Reply to unknown channel"},
        headers={"X-Admin-Key": admin_key},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "resolved"}
