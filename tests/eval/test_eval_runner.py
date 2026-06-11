"""Tests unitaires pour src.eval.runner, src.eval.report, src.eval.__main__.

Tous les tests sont OFFLINE (zéro réseau, zéro LLM réel).
RAGAS est importé paresseusement — les tests fonctionnent même sans le groupe [eval].
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest


# ---------------------------------------------------------------------------
# Helpers / stubs locaux pour éviter toute dépendance RAGAS dans les tests
# ---------------------------------------------------------------------------


class _FakeDataFrame:
    """Stub minimal pour pandas DataFrame.to_dict()."""

    def to_dict(self, orient: str = "records") -> list[dict]:
        return [
            {"faithfulness": 0.9, "answer_relevancy": 0.85, "context_precision": 0.8},
        ]


class _FakeResult:
    """Stub EvaluationResult RAGAS — expose to_pandas() et items()."""

    def to_pandas(self) -> _FakeDataFrame:
        return _FakeDataFrame()

    def items(self):
        return [
            ("faithfulness", 0.9),
            ("answer_relevancy", 0.85),
            ("context_precision", 0.8),
        ]


# ---------------------------------------------------------------------------
# Tests src.eval.report
# ---------------------------------------------------------------------------


class TestWriteReport:
    def test_report_shape(self, tmp_path: Path) -> None:
        """write_report() produit un JSON avec 'scores' et 'mean_scores' numériques."""
        from src.eval.report import write_report

        report_path = tmp_path / "report.json"
        write_report(_FakeResult(), report_path)

        assert report_path.exists()
        data = json.loads(report_path.read_text(encoding="utf-8"))

        assert "scores" in data
        assert "mean_scores" in data

        mean_scores = data["mean_scores"]
        assert "faithfulness" in mean_scores
        assert "answer_relevancy" in mean_scores
        assert "context_precision" in mean_scores

        for v in mean_scores.values():
            assert isinstance(v, (int, float)), f"score doit être numérique, got {type(v)}"

    def test_write_report_creates_parents(self, tmp_path: Path) -> None:
        """write_report() crée les répertoires parents si nécessaire."""
        from src.eval.report import write_report

        report_path = tmp_path / "nested" / "dir" / "report.json"
        write_report(_FakeResult(), report_path)
        assert report_path.exists()


class TestPrintTable:
    def test_print_table_no_crash(self, capsys: pytest.CaptureFixture) -> None:
        """print_table() ne lève pas et affiche au moins une ligne avec 'faithfulness'."""
        from src.eval.report import print_table

        print_table(_FakeResult())
        captured = capsys.readouterr()
        assert "faithfulness" in captured.out

    def test_print_table_shows_all_metrics(self, capsys: pytest.CaptureFixture) -> None:
        """print_table() affiche les 3 métriques RAGAS."""
        from src.eval.report import print_table

        print_table(_FakeResult())
        captured = capsys.readouterr()
        assert "answer_relevancy" in captured.out
        assert "context_precision" in captured.out


# ---------------------------------------------------------------------------
# Tests src.eval.runner — build_judge_llm / build_judge_embeddings
# ---------------------------------------------------------------------------


class TestBuildJudgeLlm:
    def test_build_judge_llm_uses_litellm_base_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """build_judge_llm() construit un client avec base_url se terminant par '/v1'."""
        captured_urls: list[str] = []

        class _MockAsyncOpenAI:
            def __init__(self, api_key: str, base_url: str):
                captured_urls.append(base_url)

        mock_llm_factory = MagicMock(return_value=MagicMock())

        monkeypatch.setattr("src.eval.runner._AsyncOpenAI_cls", _MockAsyncOpenAI)
        # Mock llm_factory au niveau module
        with patch("src.eval.runner._llm_factory", mock_llm_factory):
            from src.eval.runner import build_judge_llm
            build_judge_llm()

        assert len(captured_urls) >= 1
        assert captured_urls[0].endswith("/v1"), (
            f"base_url doit se terminer par '/v1', got: {captured_urls[0]!r}"
        )

    def test_build_judge_embeddings_uses_litellm_base_url(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """build_judge_embeddings() construit un client avec base_url se terminant par '/v1'."""
        captured_urls: list[str] = []

        class _MockAsyncOpenAI:
            def __init__(self, api_key: str, base_url: str):
                captured_urls.append(base_url)

        mock_embed_cls = MagicMock(return_value=MagicMock())

        monkeypatch.setattr("src.eval.runner._AsyncOpenAI_cls", _MockAsyncOpenAI)
        with patch("src.eval.runner._OpenAIEmbeddings_cls", mock_embed_cls):
            from src.eval.runner import build_judge_embeddings
            build_judge_embeddings()

        assert len(captured_urls) >= 1
        assert captured_urls[0].endswith("/v1"), (
            f"base_url doit se terminer par '/v1', got: {captured_urls[0]!r}"
        )


# ---------------------------------------------------------------------------
# Tests src.eval.runner — collect_samples
# ---------------------------------------------------------------------------


class TestCollectSamples:
    @pytest.mark.asyncio
    async def test_collect_samples_creates_eval_channel(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """collect_samples() crée une Conversation channel='eval' par question."""
        import json

        golden = tmp_path / "golden.jsonl"
        questions = [
            {"question": "Q1 ?", "ground_truth": "R1."},
            {"question": "Q2 ?", "ground_truth": "R2."},
        ]
        with golden.open("w") as f:
            for q in questions:
                f.write(json.dumps(q) + "\n")

        # Objets capturés
        added_conversations: list = []
        flushed: list = []
        committed: list = []

        class _FakePassage:
            text = "contexte passage"

        class _MockSession:
            def add(self, obj: Any) -> None:
                added_conversations.append(obj)

            async def flush(self) -> None:
                flushed.append(True)

            async def commit(self) -> None:
                committed.append(True)

        class _MockSessionCM:
            async def __aenter__(self) -> _MockSession:
                return _MockSession()

            async def __aexit__(self, *args: Any) -> None:
                pass

        mock_factory = MagicMock(return_value=_MockSessionCM())
        mock_retrieve = AsyncMock(return_value=[_FakePassage()])
        mock_run_agent = AsyncMock(return_value={"draft": "réponse générée"})

        # Stub SingleTurnSample (pas de ragas requis)
        class _StubSample:
            def __init__(self, **kwargs: Any):
                self.__dict__.update(kwargs)

        monkeypatch.setattr("src.eval.runner.async_session_factory", mock_factory)
        monkeypatch.setattr("src.eval.runner._retrieve", mock_retrieve)
        monkeypatch.setattr("src.eval.runner._run_agent", mock_run_agent)
        monkeypatch.setattr("src.eval.runner._SingleTurnSample_cls", _StubSample)

        from src.eval.runner import collect_samples

        samples = await collect_samples(golden)

        # Vérifier channel="eval"
        assert len(added_conversations) == 2
        for conv in added_conversations:
            assert conv.channel == "eval", f"channel doit être 'eval', got {conv.channel!r}"

        # Vérifier les samples produits
        assert len(samples) == 2
        assert samples[0].user_input == "Q1 ?"
        assert samples[0].response == "réponse générée"
        assert samples[0].retrieved_contexts == ["contexte passage"]
        assert samples[0].reference == "R1."

    @pytest.mark.asyncio
    async def test_collect_samples_one_session_per_question(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """collect_samples() ouvre une session DISTINCTE par question (isolation transactionnelle)."""
        import json

        golden = tmp_path / "golden.jsonl"
        questions = [
            {"question": "Q1 ?", "ground_truth": "R1."},
            {"question": "Q2 ?", "ground_truth": "R2."},
            {"question": "Q3 ?", "ground_truth": "R3."},
        ]
        with golden.open("w") as f:
            for q in questions:
                f.write(json.dumps(q) + "\n")

        factory_call_count = 0

        class _FakePassage:
            text = "ctx"

        class _MockSession:
            def add(self, obj: Any) -> None:
                pass

            async def flush(self) -> None:
                pass

            async def commit(self) -> None:
                pass

        class _MockSessionCM:
            async def __aenter__(self) -> _MockSession:
                return _MockSession()

            async def __aexit__(self, *args: Any) -> None:
                pass

        def _counting_factory():
            nonlocal factory_call_count
            factory_call_count += 1
            return _MockSessionCM()

        class _StubSample:
            def __init__(self, **kwargs: Any):
                self.__dict__.update(kwargs)

        monkeypatch.setattr("src.eval.runner.async_session_factory", _counting_factory)
        monkeypatch.setattr("src.eval.runner._retrieve", AsyncMock(return_value=[_FakePassage()]))
        monkeypatch.setattr("src.eval.runner._run_agent", AsyncMock(return_value={"draft": "r"}))
        monkeypatch.setattr("src.eval.runner._SingleTurnSample_cls", _StubSample)

        from src.eval.runner import collect_samples

        await collect_samples(golden)

        # 3 questions → 3 sessions distinctes
        assert factory_call_count == 3, (
            f"Attendu 3 sessions (une par question), got {factory_call_count}"
        )


# ---------------------------------------------------------------------------
# Tests src.eval.__main__ — CLI smoke + erreur connexion
# ---------------------------------------------------------------------------


class TestCLI:
    def test_cli_smoke(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """main() s'exécute de bout en bout avec tout mocké, write_report appelé une fois."""
        from unittest.mock import MagicMock, patch

        class _StubSample:
            user_input = "Q?"
            response = "R."
            retrieved_contexts = ["ctx"]
            reference = "R."

        stub_samples = [_StubSample()]
        stub_result = _FakeResult()

        mock_write_report = MagicMock()
        mock_print_table = MagicMock()

        # Patcher asyncio.run pour court-circuiter l'appel async sans créer de coroutine
        def _fake_asyncio_run(coro: Any) -> list:
            # Fermer la coroutine proprement pour éviter le RuntimeWarning "never awaited"
            try:
                coro.close()
            except AttributeError:
                pass
            return stub_samples

        with (
            patch("src.eval.__main__.asyncio.run", _fake_asyncio_run),
            patch("src.eval.runner.build_judge_llm", return_value=MagicMock()),
            patch("src.eval.runner.build_judge_embeddings", return_value=MagicMock()),
            patch("src.eval.__main__._ragas_evaluate", return_value=stub_result),
            patch("src.eval.__main__._EvaluationDataset_cls", return_value=MagicMock()),
            patch("src.eval.__main__._Faithfulness_cls", return_value=MagicMock()),
            patch("src.eval.__main__._AnswerRelevancy_cls", return_value=MagicMock()),
            patch("src.eval.__main__._ContextPrecision_cls", return_value=MagicMock()),
            patch("src.eval.report.write_report", mock_write_report),
            patch("src.eval.report.print_table", mock_print_table),
        ):
            from src.eval.__main__ import main
            main()

        mock_write_report.assert_called_once()

    def test_main_exits_on_connection_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """main() attrape ConnectionRefusedError et fait sys.exit(1)."""

        def _raising_asyncio_run(coro: Any) -> None:
            # Fermer proprement la coroutine avant de lever
            try:
                coro.close()
            except AttributeError:
                pass
            raise ConnectionRefusedError("LiteLLM injoignable")

        with (
            patch("src.eval.__main__.asyncio.run", _raising_asyncio_run),
        ):
            from src.eval.__main__ import main
            with pytest.raises(SystemExit) as excinfo:
                main()
            assert excinfo.value.code == 1
