"""Tests déterministes OBS-04 — LLM-as-judge asynchrone échantillonné.

Couvre :
- test_sampler_enqueues_below_threshold : random < SAMPLE_RATE → 1 enqueue_job
- test_sampler_skips_above_threshold   : random > SAMPLE_RATE → 0 enqueue
- test_sampler_never_raises            : exception pool → pas de propagation (fire-and-forget)
- test_parse_judge_score               : parsing robuste + fallback 0.5 + bornage [0, 1]
"""
from __future__ import annotations

import pytest
from uuid import uuid4


# ---------------------------------------------------------------------------
# test_sampler_enqueues_below_threshold
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sampler_enqueues_below_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    """random < SAMPLE_RATE → maybe_enqueue_judge appelle enqueue_job une fois."""
    # Forcer random.random sous le seuil (0.05 < SAMPLE_RATE 0.08)
    monkeypatch.setattr("src.eval.llm_judge.random.random", lambda: 0.05)

    # Stub pool Arq — enregistre les appels enqueue_job
    enqueued: list[tuple] = []

    class _FakePool:
        async def enqueue_job(self, fn_name: str, *args, **kwargs) -> None:  # noqa: D102
            enqueued.append((fn_name, args, kwargs))

    _pool_instance = _FakePool()

    async def _fake_get_pool() -> _FakePool:
        return _pool_instance

    monkeypatch.setattr("src.eval.llm_judge._get_or_create_pool", _fake_get_pool)

    # Import doit réussir (module existe)
    from src.eval.llm_judge import maybe_enqueue_judge

    await maybe_enqueue_judge(uuid4(), "réponse test", ["ctx1"])

    assert len(enqueued) == 1, f"Attendu 1 enqueue, obtenu {len(enqueued)}"
    assert enqueued[0][0] == "llm_judge_job"


# ---------------------------------------------------------------------------
# test_sampler_skips_above_threshold
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sampler_skips_above_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    """random > SAMPLE_RATE → maybe_enqueue_judge ne fait aucun enqueue."""
    monkeypatch.setattr("src.eval.llm_judge.random.random", lambda: 0.95)

    enqueued: list[tuple] = []

    class _FakePool:
        async def enqueue_job(self, fn_name: str, *args, **kwargs) -> None:  # noqa: D102
            enqueued.append((fn_name, args, kwargs))

    async def _fake_get_pool() -> _FakePool:
        return _FakePool()

    monkeypatch.setattr("src.eval.llm_judge._get_or_create_pool", _fake_get_pool)

    from src.eval.llm_judge import maybe_enqueue_judge

    result = await maybe_enqueue_judge(uuid4(), "réponse test", ["ctx1"])

    assert result is None
    assert len(enqueued) == 0, f"Attendu 0 enqueue, obtenu {len(enqueued)}"


# ---------------------------------------------------------------------------
# test_sampler_never_raises
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sampler_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exception dans le pool → maybe_enqueue_judge retourne None sans propager (fire-and-forget)."""
    # Forcer random sous le seuil pour entrer dans la branche enqueue
    monkeypatch.setattr("src.eval.llm_judge.random.random", lambda: 0.01)

    # Pool qui lève une exception
    def _boom():
        raise RuntimeError("Redis indisponible — test fire-and-forget")

    monkeypatch.setattr("src.eval.llm_judge._get_or_create_pool", _boom)

    from src.eval.llm_judge import maybe_enqueue_judge

    # Ne doit JAMAIS lever — fire-and-forget strict
    result = await maybe_enqueue_judge(uuid4(), "réponse test", ["ctx1"])
    assert result is None


# ---------------------------------------------------------------------------
# test_parse_judge_score
# ---------------------------------------------------------------------------


def test_parse_judge_score() -> None:
    """_parse_judge_score : parsing robuste, fallback neutre, bornage [0, 1]."""
    from src.eval.llm_judge import _parse_judge_score

    # Cas nominal — float seul
    assert _parse_judge_score("0.85") == pytest.approx(0.85)

    # Cas avec texte autour
    assert _parse_judge_score("score: 0.9 sur 1") == pytest.approx(0.9)

    # Non parsable → fallback neutre 0.5
    assert _parse_judge_score("non parsable") == pytest.approx(0.5)

    # Bornage — au-dessus de 1.0
    assert _parse_judge_score("1.5") == pytest.approx(1.0)

    # Bornage — en-dessous de 0.0 (négatif)
    assert _parse_judge_score("-0.3") == pytest.approx(0.0)
