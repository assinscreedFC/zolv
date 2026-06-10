"""Tests worker Arq — jobs d'ingestion + hooks scoped session (D-07).

Mocke le pipeline et la session : aucune I/O réelle (Redis/DB/fichiers) requise.
"""
import os
import tempfile
from unittest.mock import AsyncMock, MagicMock

import pytest

from src import worker


@pytest.mark.asyncio
async def test_ping_returns_pong() -> None:
    assert await worker.ping({}) == "pong"


@pytest.mark.asyncio
async def test_on_job_start_sets_job_id() -> None:
    await worker.on_job_start({"job_id": "job-123"})
    assert worker._job_id_var.get() == "job-123"


@pytest.mark.asyncio
async def test_on_job_end_removes_scope(monkeypatch) -> None:
    remove = AsyncMock()
    monkeypatch.setattr(worker.ScopedSession, "remove", remove)
    await worker.on_job_end({"job_id": "job-123"})
    remove.assert_awaited_once()


@pytest.mark.asyncio
async def test_ingest_upload_job_commits_and_cleans_tmp(monkeypatch) -> None:
    # Arrange — fichier tmp réel pour vérifier le cleanup en finally
    fd, tmp_path = tempfile.mkstemp(suffix=".md")
    os.close(fd)
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    monkeypatch.setattr(worker, "ScopedSession", MagicMock(return_value=session))
    ingest = AsyncMock()
    monkeypatch.setattr("src.ingestion.pipeline.ingest_document", ingest)

    # Act
    await worker.ingest_upload_job({}, "doc-1", tmp_path, "doc.md")

    # Assert — pipeline appelé, commit fait, tmp supprimé (T-2-13)
    ingest.assert_awaited_once()
    session.commit.assert_awaited_once()
    assert not os.path.exists(tmp_path)


@pytest.mark.asyncio
async def test_ingest_upload_job_cleans_tmp_on_failure(monkeypatch) -> None:
    fd, tmp_path = tempfile.mkstemp(suffix=".md")
    os.close(fd)
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    monkeypatch.setattr(worker, "ScopedSession", MagicMock(return_value=session))
    monkeypatch.setattr(
        "src.ingestion.pipeline.ingest_document",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    # Act / Assert — l'exception remonte, mais rollback + tmp cleanup ont lieu
    with pytest.raises(RuntimeError):
        await worker.ingest_upload_job({}, "doc-1", tmp_path, "doc.md")
    session.rollback.assert_awaited_once()
    assert not os.path.exists(tmp_path)


@pytest.mark.asyncio
async def test_ingest_crawl_job_commits(monkeypatch) -> None:
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    monkeypatch.setattr(worker, "ScopedSession", MagicMock(return_value=session))
    crawl = AsyncMock()
    monkeypatch.setattr("src.ingestion.pipeline.crawl_and_ingest", crawl)

    await worker.ingest_crawl_job({}, "doc-2", "https://example.com/")

    crawl.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_ingest_crawl_job_rolls_back_on_failure(monkeypatch) -> None:
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    monkeypatch.setattr(worker, "ScopedSession", MagicMock(return_value=session))
    monkeypatch.setattr(
        "src.ingestion.pipeline.crawl_and_ingest",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    with pytest.raises(RuntimeError):
        await worker.ingest_crawl_job({}, "doc-2", "https://example.com/")
    session.rollback.assert_awaited_once()


def test_worker_settings_registers_jobs() -> None:
    names = {f.__name__ for f in worker.WorkerSettings.functions}
    assert {"ingest_upload_job", "ingest_crawl_job"} <= names
