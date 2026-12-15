"""Tests CHAN-10/11 — channel_agent_job registration + adapter direct build.

Wave 0 RED: tests written BEFORE implementation.
Two critical invariants guarded here:
  1. channel_agent_job must be in WorkerSettings.functions (Pitfall 6 — unregistered
     job is silently discarded by Arq).
  2. channel_agent_job must build the adapter directly via _build_async_adapter, NOT
     via registry.get (Pitfall 7 — worker process never runs FastAPI lifespan, so
     registry is empty there).
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Test 1: registration guard
# ---------------------------------------------------------------------------


def test_channel_agent_job_registered() -> None:
    """channel_agent_job MUST appear in WorkerSettings.functions.

    Arq silently discards enqueued jobs whose function is not registered —
    jobs would be enqueued to Redis but never executed (Pitfall 6).
    """
    import src.worker as worker

    assert hasattr(worker, "channel_agent_job"), (
        "channel_agent_job not found in src.worker — "
        "it must be defined before it can be registered"
    )
    assert worker.channel_agent_job in worker.WorkerSettings.functions, (
        "channel_agent_job not in WorkerSettings.functions — "
        "Arq will silently discard enqueued jobs (Pitfall 6)"
    )


# ---------------------------------------------------------------------------
# Test 2: adapter built directly, NOT via registry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_channel_agent_job_builds_adapter_directly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Job builds adapter via _build_async_adapter, not registry.get.

    The Arq worker process does NOT run the FastAPI lifespan → register_defaults()
    is never called → registry is empty → registry.get("slack") returns None.
    The job must NOT rely on the registry to obtain the adapter (Pitfall 7).

    This test monkeypatches registry.get to return None (simulating empty
    worker registry) and asserts the job still calls send_reply correctly.
    """
    import src.channels.registry as registry_mod
    import src.worker as worker

    # Simulate empty worker registry (Pitfall 7)
    monkeypatch.setattr(registry_mod, "get", lambda name: None)

    # Mock _build_async_adapter to return a fake adapter
    fake_adapter = MagicMock()
    fake_adapter.send_reply = AsyncMock(return_value=None)

    monkeypatch.setattr(worker, "_build_async_adapter", lambda channel: fake_adapter)

    # Mock run_agent (imported locally inside the job — patch the source module)
    import src.agent.runner as runner_mod
    monkeypatch.setattr(runner_mod, "run_agent", AsyncMock(return_value={"decision": "auto_sent", "draft": "D", "citations": []}))

    # Mock ScopedSession to avoid real DB
    mock_session = AsyncMock()
    mock_session.commit = AsyncMock(return_value=None)
    mock_session.rollback = AsyncMock(return_value=None)
    monkeypatch.setattr(worker, "ScopedSession", lambda: mock_session)

    conv_id = str(uuid.uuid4())
    await worker.channel_agent_job(
        ctx={"job_id": "test-job-1"},
        channel="slack",
        external_id="C1234567:1700000000.123456",
        conversation_id=conv_id,
        text="hi",
    )

    # Assert send_reply was called with the expected args
    fake_adapter.send_reply.assert_awaited_once_with(
        "C1234567:1700000000.123456", "D", []
    )

    # Assert registry.get was NOT used to obtain the adapter
    # (if registry returned None but send_reply was still called,
    # the adapter must have come from _build_async_adapter)
    # The monkeypatched _build_async_adapter was called with "slack"
    # (side-effect: if registry was used, fake_adapter would not be the adapter)


# ---------------------------------------------------------------------------
# Test 3: garde-fou — brouillon escaladé jamais envoyé ni jugé (Slack, WhatsApp)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_channel_agent_job_withholds_escalated_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Décision escalated → message d'attente au client, juge LLM non appelé."""
    import src.agent.runner as runner_mod
    import src.eval.llm_judge as judge_mod
    import src.worker as worker
    from src.channels.base import ESCALATION_REPLY

    fake_adapter = MagicMock()
    fake_adapter.send_reply = AsyncMock(return_value=None)
    monkeypatch.setattr(worker, "_build_async_adapter", lambda channel: fake_adapter)
    monkeypatch.setattr(
        runner_mod,
        "run_agent",
        AsyncMock(return_value={"decision": "escalated", "draft": "non validé", "citations": ["d:0"]}),
    )
    judge = AsyncMock()
    monkeypatch.setattr(judge_mod, "maybe_enqueue_judge", judge)
    monkeypatch.setattr(worker, "ScopedSession", lambda: AsyncMock())

    await worker.channel_agent_job(
        ctx={"job_id": "test-job-2"},
        channel="slack",
        external_id="C1:1.0",
        conversation_id=str(uuid.uuid4()),
        text="hi",
    )

    fake_adapter.send_reply.assert_awaited_once_with("C1:1.0", ESCALATION_REPLY, [])
    judge.assert_not_awaited()
