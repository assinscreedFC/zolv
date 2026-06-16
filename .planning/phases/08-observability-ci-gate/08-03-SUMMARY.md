---
phase: 08-observability-ci-gate
plan: "03"
subsystem: eval-ci
tags: [deepeval, dag-metric, ci-gate, faithfulness, litellm, anti-regression, obs-03]
dependency_graph:
  requires: [08-01 (deepeval==4.0.6 groupe eval), eval/golden.jsonl]
  provides: [tests/test_eval/test_ci_gate.py, eval/baseline.json, .github/workflows/eval.yml, tools/precompute_golden.py]
  affects: [src/config.py (LLM_JUDGE_MODEL), eval/golden.jsonl (Option A enrichissement à faire)]
tech_stack:
  added:
    - deepeval==4.0.6 DAGMetric (arbre décision binaire — pas G-Eval)
    - LiteLLMModel (deepeval.models.llms.litellm_model) juge souverain température 0
    - pytest-timeout (CI workflow)
  patterns:
    - gate CI judge-only Option A (golden pré-calculé, sans agent live en CI)
    - garde non-skippable test_golden_is_precomputed (BLOCKER 4 anti silent-skip)
    - _compute_avg_faithfulness / _assert_no_regression séparées pour testabilité
    - monkeypatch déterministe sur _compute_avg_faithfulness (tests logique sans deepeval réel)
key_files:
  created:
    - tests/test_eval/__init__.py
    - tests/test_eval/test_ci_gate.py
    - eval/baseline.json
    - .github/workflows/eval.yml
    - tools/precompute_golden.py
  modified:
    - src/config.py (LLM_JUDGE_MODEL + LLM_JUDGE_SAMPLE_RATE)
decisions:
  - "DAGMetric (arbre de décision binaire, scores discrets) vs G-Eval — scores discrets garantissent déterminisme CI (Pitfall 10)"
  - "LiteLLMModel(temperature=0) directement dans deepeval (pas set_litellm_model) — set_litellm_model absent en deepeval 4.0.6, LiteLLMModel est l'API correcte"
  - "import depuis deepeval.metrics.dag (package __init__) pas deepeval.metrics.dag.dag — NonBinaryJudgementNode introuvable dans dag.dag, disponible dans dag/__init__.py"
  - "test_golden_is_precomputed sans skipif — garantit que le gate ne peut jamais dégénérer en stub logic-only (BLOCKER 4)"
  - "Option A documentée : proxy LiteLLM + DB requis pour precompute_golden.py (outil fourni), golden commitable après exécution"
  - "baseline.json = {} placeholder : première exécution CI écrira la baseline réelle via _assert_no_regression (pas d'échec à la première exécution)"
  - "LLM_JUDGE_MODEL ajouté à src/config.py (Rule 2 — champ manquant requis par le gate)"
metrics:
  duration_minutes: 9
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_modified: 6
---

# Phase 08 Plan 03: DeepEval CI Gate Summary

**One-liner:** Gate CI DeepEval DAGMetric (arbre binaire, temp 0) sur eval/golden.jsonl avec garde non-skippable anti silent-skip et workflow GitHub Actions `deepeval-gate`.

## What Was Built

Gate CI de régression de fidélité pour Zolv v2.0 (OBS-03) :

- `tests/test_eval/test_ci_gate.py` : gate complet avec deux fonctions séparées (`_compute_avg_faithfulness` / `_assert_no_regression`), 4 tests logique déterministes (monkeypatch), garde non-skippable `test_golden_is_precomputed`, smoke skippable
- `eval/baseline.json` : placeholder `{}` — première exécution CI écrira la baseline réelle
- `.github/workflows/eval.yml` : job `deepeval-gate` déclenché sur PR touchant `src/agent/**`, `src/rag/**`, `src/eval/**`, `eval/golden.jsonl`, `eval/baseline.json`, `tests/test_eval/**`
- `tools/precompute_golden.py` : utilitaire Option A pour enrichir le golden avec `actual_output` + `contexts` (nécessite proxy LiteLLM + DB)
- `src/config.py` : `LLM_JUDGE_MODEL` + `LLM_JUDGE_SAMPLE_RATE` ajoutés

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 0 | Wave 0 tests gate + garde golden pré-calculé + baseline | 588f41e | tests/test_eval/__init__.py, tests/test_eval/test_ci_gate.py, eval/baseline.json |
| 1 | Gate DAGMetric réel + pré-calcul golden Option A | f86b71c | tests/test_eval/test_ci_gate.py (impl), src/config.py, tools/precompute_golden.py |
| 2 | GitHub Actions eval.yml + baseline initiale | 88f72ee | .github/workflows/eval.yml, eval/baseline.json |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Import DAGMetric nodes depuis deepeval.metrics.dag (pas .dag.dag)**
- **Found during:** Task 1 (vérification API deepeval 4.0.6 installée)
- **Issue:** RESEARCH.md référençait `from deepeval.metrics.dag.dag import NonBinaryJudgementNode, BinaryJudgementNode, TaskNode` — importation échoue en 4.0.6 (`ImportError: cannot import name 'NonBinaryJudgementNode' from 'deepeval.metrics.dag.dag'`). Ces classes sont dans `deepeval.metrics.dag` (package `__init__`).
- **Fix:** Imports depuis `deepeval.metrics.dag` directement.
- **Files modified:** `tests/test_eval/test_ci_gate.py`
- **Commit:** f86b71c

**2. [Rule 1 - Bug] set_litellm_model() absent en deepeval 4.0.6**
- **Found during:** Task 1 (vérification API deepeval)
- **Issue:** RESEARCH.md et PLAN référençaient `deepeval.set_litellm_model()` — attribut absent dans deepeval 4.0.6. L'API correcte est `LiteLLMModel(model=..., api_key=..., base_url=..., temperature=0)`.
- **Fix:** Utilisation de `deepeval.models.llms.litellm_model.LiteLLMModel` avec `temperature=0`.
- **Files modified:** `tests/test_eval/test_ci_gate.py`
- **Commit:** f86b71c

**3. [Rule 2 - Missing config] LLM_JUDGE_MODEL manquant dans src/config.py**
- **Found during:** Task 1 (implémentation _compute_avg_faithfulness)
- **Issue:** `LLM_JUDGE_MODEL` présent dans `.env.example` et utilisé par le gate, mais absent de `Settings`.
- **Fix:** Ajout de `LLM_JUDGE_MODEL: str = "openai/gpt-4o-mini"` et `LLM_JUDGE_SAMPLE_RATE: float = 0.08` dans `src/config.py`.
- **Files modified:** `src/config.py`
- **Commit:** f86b71c

## Protocole Anti-flakiness (non négociable — T-08-16)

Avant d'activer la branch protection GitHub sur `deepeval-gate` :

1. Enrichir le golden via `uv run python tools/precompute_golden.py`
2. Committer `eval/golden.jsonl` enrichi
3. Lancer `pytest tests/test_eval/test_ci_gate.py` **5 fois** sur le même commit
4. Si un run diffère de >0.05, ne pas activer la branch protection (vérification manuelle — 08-VALIDATION.md Manual-Only)
5. Résolution de flakiness : un seul provider LiteLLM (pas de router fallback), température 0, DAGMetric (scores discrets)

## Pré-calcul golden (Option A) — Instructions utilisateur

Le gate CI exige que `eval/golden.jsonl` soit enrichi avec `actual_output` et `contexts` avant d'être fonctionnel. `test_golden_is_precomputed` échoue tant que le pré-calcul n'a pas été exécuté — c'est volontaire (anti silent-skip BLOCKER 4).

Pour initialiser le golden :
```bash
# 1. Démarrer la stack (proxy LiteLLM + DB + agent)
docker compose up -d

# 2. Pré-calculer
uv run python tools/precompute_golden.py

# 3. Committer le golden enrichi
git add eval/golden.jsonl && git commit -m "chore: pré-calculer golden Option A (OBS-03)"

# 4. Vérifier la garde
uv run python -m pytest tests/test_eval/test_ci_gate.py::test_golden_is_precomputed -q

# 5. Lancer le gate complet (écrira la baseline réelle)
uv run python -m pytest tests/test_eval/test_ci_gate.py -q

# 6. Committer la baseline
git add eval/baseline.json && git commit -m "chore: baseline fidélité initiale (OBS-03)"
```

## Known Stubs

- `eval/baseline.json` = `{}` — baseline placeholder. La première exécution CI avec un golden pré-calculé écrira la baseline réelle via `_assert_no_regression` (gate skipera, pas d'échec).
- `eval/golden.jsonl` ne contient pas encore `actual_output`/`contexts` — `test_golden_is_precomputed` échoue intentionnellement. Lancer `tools/precompute_golden.py` pour activer le gate complet.

## Threat Flags

Aucun nouveau threat surface au-delà du threat model du plan (T-08-14, T-08-15, T-08-16 mitigés).

## Self-Check: PASSED

- [x] `tests/test_eval/__init__.py` existe
- [x] `tests/test_eval/test_ci_gate.py` existe
- [x] `eval/baseline.json` existe et est JSON valide
- [x] `.github/workflows/eval.yml` existe avec `deepeval-gate`
- [x] `tools/precompute_golden.py` existe
- [x] `grep "REGRESSION_THRESHOLD = 0.05" tests/test_eval/test_ci_gate.py` matche
- [x] `grep "eval/golden.jsonl" tests/test_eval/test_ci_gate.py` matche (PAS golden_fr.jsonl)
- [x] 3 fonctions séparées : `_compute_avg_faithfulness`, `_assert_no_regression`, `test_golden_is_precomputed`
- [x] Aucun import deepeval au module-level
- [x] `test_golden_is_precomputed` sans `@pytest.mark.skipif`
- [x] Commits 588f41e, f86b71c, 88f72ee existent
- [x] 4 tests logique verts (scoring stubbé), garde non-skippable échoue fort (golden non pré-calculé), smoke skippé proprement
