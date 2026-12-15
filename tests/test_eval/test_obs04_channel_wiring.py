"""Tests OBS-04 — channel_agent_job calls maybe_enqueue_judge after agent reply.

Verifies that the LLM-as-judge sampler hook is wired into the async channel path
(Slack, WhatsApp via channel_agent_job in src/worker.py), matching the same
coverage as the widget hot-path (chat.py).

Behavioral invariant: when channel_agent_job produces a non-empty draft, it must
call maybe_enqueue_judge (fire-and-forget). Sampler probability and Redis are
monkeypatched — no live infra required.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_channel_agent_job_calls_maybe_enqueue_judge_when_draft_nonempty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """channel_agent_job calls maybe_enqueue_judge when draft is non-empty (OBS-04).

    Monkeypatches:
    - run_agent → returns draft + citations (no DB/LLM)
    - ScopedSession → no-op async mock (no DB)
    - _build_async_adapter → fake adapter with AsyncMock send_reply
    - src.worker.maybe_enqueue_judge → spy AsyncMock (records calls)
    """
    import src.worker as worker
    import src.agent.runner as runner_mod

    # Stub run_agent — returns a non-empty draft with one citation
    monkeypatch.setattr(
        runner_mod,
        "run_agent",
        AsyncMock(
            return_value={
                "decision": "auto_sent",
                "draft": "Votre commande CMD123 est en cours de livraison.",
                "citations": [{"text": "livraison sous 48h"}],
            }
        ),
    )

    # Stub ScopedSession — no real DB
    mock_session = AsyncMock()
    mock_session.commit = AsyncMock(return_value=None)
    mock_session.rollback = AsyncMock(return_value=None)
    monkeypatch.setattr(worker, "ScopedSession", lambda: mock_session)

    # Stub adapter — records send_reply call
    fake_adapter = MagicMock()
    fake_adapter.send_reply = AsyncMock(return_value=None)
    monkeypatch.setattr(worker, "_build_async_adapter", lambda channel: fake_adapter)

    # Spy on maybe_enqueue_judge — record calls without hitting Redis.
    # channel_agent_job imports maybe_enqueue_judge locally inside the function body,
    # so we patch the source module (src.eval.llm_judge) where the name lives.
    enqueued_calls: list[tuple] = []

    async def _spy_enqueue(conversation_id, draft, contexts) -> None:
        enqueued_calls.append((conversation_id, draft, contexts))

    import src.eval.llm_judge as judge_mod
    monkeypatch.setattr(judge_mod, "maybe_enqueue_judge", _spy_enqueue)

    conv_id = str(uuid.uuid4())
    await worker.channel_agent_job(
        ctx={"job_id": "test-obs04-wiring"},
        channel="slack",
        external_id="C9999:1700000000.000001",
        conversation_id=conv_id,
        text="où est ma commande?",
    )

    assert len(enqueued_calls) == 1, (
        f"OBS-04: maybe_enqueue_judge doit être appelé 1 fois quand draft non vide, "
        f"obtenu {len(enqueued_calls)} appel(s)"
    )
    called_conv_id, called_draft, called_contexts = enqueued_calls[0]
    assert str(called_conv_id) == conv_id, (
        f"OBS-04: conversation_id transmis incorrectement — attendu {conv_id}, obtenu {called_conv_id}"
    )
    assert "CMD123" in called_draft, (
        f"OBS-04: draft transmis incorrectement à maybe_enqueue_judge: {called_draft!r}"
    )
    assert called_contexts == ["livraison sous 48h"], (
        f"OBS-04: contexts extraits incorrectement des citations: {called_contexts!r}"
    )


@pytest.mark.asyncio
async def test_channel_agent_job_skips_enqueue_when_draft_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """channel_agent_job does NOT call maybe_enqueue_judge when draft is empty (OBS-04).

    An empty draft means there is nothing to judge — the hook must be skipped.
    This guards the `if draft:` guard in channel_agent_job.
    """
    import src.worker as worker
    import src.agent.runner as runner_mod

    monkeypatch.setattr(
        runner_mod,
        "run_agent",
        AsyncMock(return_value={"draft": "", "citations": []}),
    )

    mock_session = AsyncMock()
    mock_session.commit = AsyncMock(return_value=None)
    mock_session.rollback = AsyncMock(return_value=None)
    monkeypatch.setattr(worker, "ScopedSession", lambda: mock_session)

    fake_adapter = MagicMock()
    fake_adapter.send_reply = AsyncMock(return_value=None)
    monkeypatch.setattr(worker, "_build_async_adapter", lambda channel: fake_adapter)

    enqueued_calls: list[tuple] = []

    async def _spy_enqueue(conversation_id, draft, contexts) -> None:
        enqueued_calls.append((conversation_id, draft, contexts))

    import src.eval.llm_judge as judge_mod
    monkeypatch.setattr(judge_mod, "maybe_enqueue_judge", _spy_enqueue)

    await worker.channel_agent_job(
        ctx={"job_id": "test-obs04-empty-draft"},
        channel="slack",
        external_id="C9999:1700000000.000002",
        conversation_id=str(uuid.uuid4()),
        text="ping",
    )

    assert len(enqueued_calls) == 0, (
        f"OBS-04: maybe_enqueue_judge ne doit PAS être appelé quand draft est vide, "
        f"obtenu {len(enqueued_calls)} appel(s)"
    )
