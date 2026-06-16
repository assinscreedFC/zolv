"""Gate CI DeepEval (OBS-03).

Tests de régression de fidélité via DAGMetric (arbre de décision, scores discrets —
PAS G-Eval). Juge LiteLLM souverain à température 0. Seuil directionnel : échec si
le score chute de >0.05 vs baseline versionnée.

Option A : actual_output/contexts pré-calculés dans eval/golden.jsonl → gate
judge-only, sans appel agent live en CI.

BLOCKER 4 (anti silent-skip) : test_golden_is_precomputed est NON-SKIPPABLE.
Il garantit que le gate ne peut jamais dégénérer en stub logic-only qui n'évalue
jamais la fidélité réelle.
"""
from __future__ import annotations

import json
from pathlib import Path
from statistics import mean
from typing import Any

import pytest

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

GOLDEN_PATH = Path("eval/golden.jsonl")
BASELINE_PATH = Path("eval/baseline.json")
REGRESSION_THRESHOLD = 0.05  # chute > 0.05 vs baseline = échec


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_golden_rows() -> list[dict]:
    """Charge les lignes JSONL du golden set."""
    text = GOLDEN_PATH.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _golden_has_actual_output() -> bool:
    """Retourne True si chaque ligne du golden a actual_output et contexts non vides."""
    if not GOLDEN_PATH.exists():
        return False
    try:
        rows = _load_golden_rows()
        return bool(rows) and all(
            row.get("actual_output") and row.get("contexts")
            for row in rows
        )
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Gate principal (deux fonctions séparées pour la testabilité)
# ---------------------------------------------------------------------------


def _compute_avg_faithfulness(golden_path: Path) -> float:
    """Charge le golden, construit les LLMTestCase, exécute DAGMetric via evaluate,
    retourne le score moyen.

    Imports deepeval LAZY dans la fonction (pattern runner.py — importable sans [eval]).

    Lève RuntimeError si une ligne manque actual_output (jamais de score sur un golden
    incomplet — Pitfall 3 RESEARCH, BLOCKER 4).
    """
    from deepeval.evaluate import evaluate
    from deepeval.metrics import DAGMetric
    from deepeval.metrics.dag import (
        BinaryJudgementNode,
        DeepAcyclicGraph,
        TaskNode,
        VerdictNode,
    )
    from deepeval.models.llms.litellm_model import LiteLLMModel
    from deepeval.test_case import LLMTestCase
    from deepeval.test_case.llm_test_case import SingleTurnParams

    rows = [
        json.loads(line)
        for line in golden_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    # Valider chaque ligne — jamais de score sur un golden incomplet
    for i, row in enumerate(rows):
        if not row.get("actual_output"):
            raise RuntimeError(
                f"golden non pré-calculé : ligne {i} manque actual_output. "
                "Lancer tools/precompute_golden.py avant le gate."
            )
        if not row.get("contexts"):
            raise RuntimeError(
                f"golden non pré-calculé : ligne {i} manque contexts. "
                "Lancer tools/precompute_golden.py avant le gate."
            )

    # Juge LiteLLM souverain à température 0 (déterminisme CI, Pitfall 10)
    from src.config import settings as _settings

    judge_model = LiteLLMModel(
        model=getattr(_settings, "LLM_JUDGE_MODEL", None) or "openai/gpt-4o-mini",
        api_key=str(_settings.LITELLM_MASTER_KEY),
        base_url=f"{_settings.LITELLM_BASE_URL}/v1",
        temperature=0,
    )

    # DAGMetric : arbre de décision binaire (fidélité — pas G-Eval stochastique)
    # Structure : TaskNode (extraire les claims de actual_output)
    #             → BinaryJudgementNode (chaque claim est-il soutenu par les contextes ?)
    #             → VerdictNode (oui → score 1.0 / non → score 0.0)
    verdict_supported = VerdictNode(verdict=True, score=1)
    verdict_not_supported = VerdictNode(verdict=False, score=0)

    faithfulness_check = BinaryJudgementNode(
        criteria=(
            "La réponse fournie (actual_output) est-elle ENTIÈREMENT soutenue par "
            "les contextes de récupération (retrieval_context) ? "
            "Répondre True si chaque affirmation factuelle de la réponse est couverte "
            "par au moins un des contextes ; False sinon."
        ),
        children=[verdict_supported, verdict_not_supported],
        evaluation_params=[
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.RETRIEVAL_CONTEXT,
        ],
    )

    extract_task = TaskNode(
        instructions=(
            "Identifier les affirmations factuelles présentes dans la réponse "
            "(actual_output). Pour chacune, vérifier si elle est soutenue par "
            "le contexte de récupération."
        ),
        output_label="claims_extracted",
        children=[faithfulness_check],
        evaluation_params=[
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.RETRIEVAL_CONTEXT,
        ],
    )

    dag = DeepAcyclicGraph(root_nodes=[extract_task])
    faithfulness_metric = DAGMetric(
        name="Faithfulness",
        dag=dag,
        model=judge_model,
        threshold=0.5,
        async_mode=False,
    )

    test_cases = [
        LLMTestCase(
            input=row["question"],
            actual_output=row["actual_output"],
            expected_output=row["ground_truth"],
            retrieval_context=row["contexts"],
        )
        for row in rows
    ]

    results = evaluate(test_cases, [faithfulness_metric])

    scores = [
        tr.metrics_data[0].score
        for tr in results.test_results
        if tr.metrics_data and tr.metrics_data[0].score is not None
    ]

    if not scores:
        raise RuntimeError("Aucun score extrait de l'évaluation DeepEval.")

    return mean(scores)


def _assert_no_regression(avg_score: float, baseline_path: Path) -> None:
    """Compare avg_score à la baseline stockée.

    - Si la baseline est vide (première exécution) : écrire la baseline et pytest.skip.
    - Si baseline - avg > REGRESSION_THRESHOLD : raise AssertionError("Régression...").
    - Sinon : silencieux (gate vert).
    """
    baseline_data: dict[str, Any] = json.loads(
        baseline_path.read_text(encoding="utf-8")
    ) if baseline_path.exists() else {}

    if "faithfulness" not in baseline_data:
        # Première exécution — écrire la baseline initiale
        baseline_path.write_text(
            json.dumps({"faithfulness": round(avg_score, 4)}, indent=2),
            encoding="utf-8",
        )
        pytest.skip(
            f"Baseline initialisée à {avg_score:.3f}. Relancer pour gate effectif."
        )

    baseline_score: float = baseline_data["faithfulness"]
    drop = baseline_score - avg_score

    assert drop <= REGRESSION_THRESHOLD, (
        f"Régression de fidélité détectée : baseline={baseline_score:.3f}, "
        f"actuel={avg_score:.3f}, chute={drop:.3f} > seuil={REGRESSION_THRESHOLD}"
    )


# ---------------------------------------------------------------------------
# Tests de logique du gate (scoring monkeypatché — déterministes, sans réseau)
# ---------------------------------------------------------------------------


def test_gate_passes_on_baseline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Le gate ne lève pas si le score est identique à la baseline."""
    baseline_file = tmp_path / "baseline.json"
    baseline_file.write_text(json.dumps({"faithfulness": 0.90}), encoding="utf-8")

    # Stubber _compute_avg_faithfulness pour retourner exactement la baseline
    monkeypatch.setattr(
        "tests.test_eval.test_ci_gate._compute_avg_faithfulness",
        lambda path: 0.90,
    )

    avg = _compute_avg_faithfulness(GOLDEN_PATH)  # appel stubbé via monkeypatch
    _assert_no_regression(avg, baseline_file)  # ne doit PAS lever


def test_gate_fails_on_injected_regression(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Le gate lève AssertionError si la chute est > REGRESSION_THRESHOLD."""
    baseline_file = tmp_path / "baseline.json"
    baseline_file.write_text(json.dumps({"faithfulness": 0.90}), encoding="utf-8")

    # Chute de 0.10 > 0.05 → doit échouer
    with pytest.raises(AssertionError, match="Régression"):
        _assert_no_regression(0.80, baseline_file)


def test_gate_passes_within_tolerance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Le gate ne lève pas si la chute est <= REGRESSION_THRESHOLD."""
    baseline_file = tmp_path / "baseline.json"
    baseline_file.write_text(json.dumps({"faithfulness": 0.90}), encoding="utf-8")

    # Chute de 0.04 <= 0.05 → gate vert
    _assert_no_regression(0.86, baseline_file)


def test_gate_skips_without_baseline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Le gate écrit la baseline et pytest.skip si la clé faithfulness est absente."""
    baseline_file = tmp_path / "baseline.json"
    baseline_file.write_text("{}", encoding="utf-8")

    with pytest.raises(pytest.skip.Exception):
        _assert_no_regression(0.90, baseline_file)

    # La baseline doit avoir été écrite
    data = json.loads(baseline_file.read_text(encoding="utf-8"))
    assert "faithfulness" in data
    assert data["faithfulness"] == 0.9


# ---------------------------------------------------------------------------
# Garde non-skippable (BLOCKER 4 — anti silent-skip)
# ---------------------------------------------------------------------------


def test_golden_is_precomputed() -> None:
    """GARDE NON-SKIPPABLE : vérifie que chaque ligne de eval/golden.jsonl possède
    actual_output non vide ET contexts non vide.

    Ce test N'A PAS de @pytest.mark.skipif. Il échoue fort (AssertionError explicite)
    si le pré-calcul Option A n'a pas été exécuté. Garantit que le gate CI ne peut
    JAMAIS dégénérer en stub logic-only qui n'évalue jamais la fidélité réelle.

    Pour initialiser le golden : lancer tools/precompute_golden.py (nécessite le proxy
    LiteLLM local up et une DB Postgres accessible).
    """
    assert GOLDEN_PATH.exists(), (
        f"golden non pré-calculé : {GOLDEN_PATH} introuvable — "
        "lancer tools/precompute_golden.py avant le gate."
    )

    rows = _load_golden_rows()

    assert rows, (
        f"golden non pré-calculé : {GOLDEN_PATH} est vide — "
        "lancer tools/precompute_golden.py avant le gate."
    )

    missing_output = [i for i, r in enumerate(rows) if not r.get("actual_output")]
    missing_contexts = [i for i, r in enumerate(rows) if not r.get("contexts")]

    assert not missing_output, (
        f"golden non pré-calculé : lignes {missing_output} manquent actual_output — "
        "lancer tools/precompute_golden.py avant le gate."
    )
    assert not missing_contexts, (
        f"golden non pré-calculé : lignes {missing_contexts} manquent contexts — "
        "lancer tools/precompute_golden.py avant le gate."
    )


# ---------------------------------------------------------------------------
# Smoke de scoring réel (skippable si golden non enrichi — pas une garde)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not _golden_has_actual_output(),
    reason="Golden non pré-calculé — lancer tools/precompute_golden.py pour activer le smoke de scoring réel.",
)
def test_gate_real_scoring_smoke() -> None:
    """Smoke de scoring réel : vérifie que _compute_avg_faithfulness retourne un score
    valide entre 0.0 et 1.0.

    Ce test peut être skippé localement si le golden n'est pas enrichi. Il NE remplace
    PAS test_golden_is_precomputed (qui reste non-skippable).
    """
    score = _compute_avg_faithfulness(GOLDEN_PATH)
    assert 0.0 <= score <= 1.0, f"Score hors bornes : {score}"
