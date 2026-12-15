"""CLI point d'entrée : python -m src.eval (EVAL-01).

Usage:
    python -m src.eval

Charge eval/golden.jsonl, collecte les échantillons via le pipeline RAG + agent,
score via RAGAS 0.4.3 (faithfulness, answer_relevancy, context_precision) routé
sur le stack LiteLLM/Infinity local (souverain, zéro egress), et écrit
eval/report.json + une table ASCII.

SÉCURITÉ :
- T-06-10 : GOLDEN_PATH hardcodé — pas de paramètre utilisateur (pas de path traversal).
- LiteLLM injoignable → message explicite + sys.exit(1) (RESEARCH Open Question 2).
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

GOLDEN_PATH = Path("eval/golden.jsonl")
REPORT_PATH = Path("eval/report.json")

# ---------------------------------------------------------------------------
# Slots patchables pour les tests (monkeypatch sans importer ragas)
# ---------------------------------------------------------------------------

_ragas_evaluate: Any = None
_EvaluationDataset_cls: Any = None
_Faithfulness_cls: Any = None
_AnswerRelevancy_cls: Any = None
_ContextPrecision_cls: Any = None
_RunConfig_cls: Any = None


def _get_ragas_evaluate():
    global _ragas_evaluate
    if _ragas_evaluate is None:
        from ragas import evaluate
        _ragas_evaluate = evaluate
    return _ragas_evaluate


def _get_evaluation_dataset():
    global _EvaluationDataset_cls
    if _EvaluationDataset_cls is None:
        from ragas import EvaluationDataset
        _EvaluationDataset_cls = EvaluationDataset
    return _EvaluationDataset_cls


def _get_faithfulness():
    global _Faithfulness_cls
    if _Faithfulness_cls is None:
        # Utiliser la classe legacy (ragas.metrics.base.Metric) — ragas 0.4.3
        # ragas.evaluate() vérifie isinstance(m, Metric) de l'ancienne API.
        # ragas.metrics.collections hérite de BaseMetric (nouvelle API), incompatible.
        from ragas.metrics._faithfulness import Faithfulness
        _Faithfulness_cls = Faithfulness
    return _Faithfulness_cls


def _get_answer_relevancy():
    global _AnswerRelevancy_cls
    if _AnswerRelevancy_cls is None:
        from ragas.metrics._answer_relevance import AnswerRelevancy
        _AnswerRelevancy_cls = AnswerRelevancy
    return _AnswerRelevancy_cls


def _get_context_precision():
    global _ContextPrecision_cls
    if _ContextPrecision_cls is None:
        from ragas.metrics._context_precision import ContextPrecision
        _ContextPrecision_cls = ContextPrecision
    return _ContextPrecision_cls


def _get_run_config():
    global _RunConfig_cls
    if _RunConfig_cls is None:
        from ragas.run_config import RunConfig
        _RunConfig_cls = RunConfig
    return _RunConfig_cls


# ---------------------------------------------------------------------------
# Collecte async (wrappée pour asyncio.run)
# ---------------------------------------------------------------------------


async def _collect() -> list:
    """Collecte avec cycle de vie checkpointer — le CLI tourne hors lifespan FastAPI."""
    from src.agent.checkpointer import close_checkpointer, init_checkpointer
    from src.eval.runner import collect_samples

    await init_checkpointer()
    try:
        return await collect_samples(GOLDEN_PATH)
    finally:
        await close_checkpointer()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Lance l'éval complète et écrit le rapport."""
    try:
        print(f"[eval] Chargement golden dataset : {GOLDEN_PATH}")
        samples = asyncio.run(_collect())
        print(f"[eval] {len(samples)} échantillons collectés")

        from src.eval.runner import build_judge_llm, build_judge_embeddings
        from src.eval.report import write_report, print_table

        llm = build_judge_llm()
        emb = build_judge_embeddings()

        evaluate = _get_ragas_evaluate()
        EvaluationDataset = _get_evaluation_dataset()
        Faithfulness = _get_faithfulness()
        AnswerRelevancy = _get_answer_relevancy()
        ContextPrecision = _get_context_precision()

        RunConfig = _get_run_config()

        dataset = EvaluationDataset(samples=samples)
        # Instancier sans args — aevaluate() assigne llm/emb depuis les params top-level
        # (reset automatique après scoring → thread-safe entre runs).
        # RunConfig : timeout 120 s + 3 retries pour absorber les rate-limits des fournisseurs gratuits.
        result = evaluate(
            dataset=dataset,
            metrics=[Faithfulness(), AnswerRelevancy(), ContextPrecision()],
            llm=llm,
            embeddings=emb,
            run_config=RunConfig(timeout=120, max_retries=3, max_wait=60),
        )

        write_report(result, REPORT_PATH)
        print_table(result)
        print(f"[eval] Rapport écrit : {REPORT_PATH}")

    except (ConnectionRefusedError, ConnectionError) as exc:
        print(
            f"[eval] ERREUR : LiteLLM injoignable ({exc}).\n"
            "Vérifiez que le stack Docker est lancé : docker compose up"
        )
        sys.exit(1)
    except PermissionError as exc:
        print(f"[eval] ERREUR : impossible d'écrire le rapport ({exc}).")
        sys.exit(1)


if __name__ == "__main__":
    main()
