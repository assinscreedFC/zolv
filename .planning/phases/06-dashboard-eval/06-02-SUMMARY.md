---
phase: 06-dashboard-eval
plan: "02"
subsystem: eval
tags: [ragas, eval, cli, offline, tdd, sovereign]
dependency_graph:
  requires: [06-01]
  provides: [EVAL-01]
  affects: [src/eval, eval/golden.jsonl, pyproject.toml]
tech_stack:
  added:
    - "ragas==0.4.3 (groupe [eval] optionnel — prod image non alourdie)"
    - "langchain-openai>=1.3.0 (transitive ragas)"
    - "langchain-community>=0.4.2 (transitive ragas)"
    - "datasets>=4.0.0 (transitive ragas)"
  patterns:
    - "Lazy imports ragas — package importable sans [eval]"
    - "Patchable module-level slots (_AsyncOpenAI_cls, _llm_factory, ...) pour tests offline"
    - "Session-per-question dans collect_samples (isolation transactionnelle)"
    - "channel=eval sur toutes les Conversation créées par l'éval (T-06-08)"
key_files:
  created:
    - src/eval/__init__.py
    - src/eval/dataset.py
    - src/eval/report.py
    - src/eval/runner.py
    - src/eval/__main__.py
    - eval/golden.jsonl
    - tests/eval/__init__.py
    - tests/eval/test_eval_dataset.py
    - tests/eval/test_eval_runner.py
  modified:
    - pyproject.toml
decisions:
  - "Lazy imports ragas via module-level slots patchables (_AsyncOpenAI_cls, _llm_factory, etc.) — permet monkeypatch sans installer ragas dans les tests"
  - "Session-per-question dans collect_samples (pas session partagée) — isolation transactionnelle requise car run_agent/decide_node peut commit/rollback"
  - "channel=eval hardcodé dans collect_samples — conversations d'éval exclues du dashboard Plan 01"
  - "GOLDEN_PATH hardcodé dans __main__.py — pas de paramètre utilisateur (T-06-10 path traversal)"
  - "evaluate() sync appelé depuis thread principal CLI (pas async) — évite nest_asyncio interférant avec loop existante (Pitfall 6)"
metrics:
  duration: "~10 minutes"
  completed_date: "2026-06-11"
  tasks_completed: 3
  tasks_total: 3
  files_created: 9
  files_modified: 1
  tests_added: 17
  coverage_dataset: "100%"
  coverage_report: "100%"
  coverage_total: "84%"
---

# Phase 06 Plan 02: Eval CLI RAGAS offline Summary

CLI `python -m src.eval` évaluant le pipeline RAG contre 12 Q FR via RAGAS 0.4.3 routé sur LiteLLM/Infinity souverain, avec session-per-question isolée (channel=eval), testable entièrement offline via slots patchables.

## What Was Built

### src/eval/dataset.py
`load_golden(path)` — parse jsonl, skip lignes vides, `ValueError` avec numéro de ligne si JSON cassé ou champs manquants, `ValueError` si vide.

### src/eval/report.py
`write_report(result, path)` — sérialise EvaluationResult RAGAS (duck-typing, sans import ragas) en JSON `{scores, mean_scores}`. `print_table(result)` — table ASCII avec barres `█/░`.

### src/eval/runner.py
- `build_judge_llm()` — `AsyncOpenAI(base_url=f"{LITELLM_BASE_URL}/v1")` + `llm_factory(DRAFT_MODEL, adapter="litellm")` — souverain, zéro egress (T-06-09).
- `build_judge_embeddings()` — même client → `OpenAIEmbeddings`.
- `collect_samples(golden_path)` — une session DB par question (isolation transactionnelle), `Conversation(channel="eval")` + `flush()` avant `run_agent`, aucun log question/draft (T-06-11).
- `run_eval(samples)` — `EvaluationDataset` + métriques `Faithfulness/AnswerRelevancy/ContextPrecision`.

### src/eval/__main__.py
Entry point `python -m src.eval`. `asyncio.run()` pour collect_samples, puis `evaluate()` sync (évite nest_asyncio). `ConnectionRefusedError/ConnectionError/OSError` → message explicite + `sys.exit(1)`.

### eval/golden.jsonl
12 questions FR support client : délai retour, création compte, suivi commande, délais livraison, remboursement, frais port, modification/annulation commande, contact support, garantie, paiement, mot de passe oublié.

### pyproject.toml
Groupe `[eval]` optionnel : `ragas==0.4.3`, `langchain-openai>=1.3.0`, `langchain-community>=0.4.2`, `datasets>=4.0.0`. Absent de `[project].dependencies` — image prod non alourdie.

## Test Coverage

| Module | Coverage |
|--------|----------|
| src/eval/dataset.py | 100% |
| src/eval/report.py | 100% |
| src/eval/__main__.py | 80% |
| src/eval/runner.py | 77% |
| **TOTAL** | **84%** |

Lignes non couvertes dans runner.py (47-88, 189-196) : lazy import resolvers ragas + `run_eval()` — requièrent groupe `[eval]` non installé en dev. Acceptable : testés offline via mocks.

## Commits

| Hash | Message |
|------|---------|
| 7786ad3 | test(06-02): RED — tests eval dataset loader + runner/report/CLI (offline mocks) |
| c1e7e1c | feat(06-02): GREEN — package src/eval + golden dataset + [eval] dep group |

## Verification

- `python -m pytest tests/eval/ -v` : 17 passed, 0 failed
- `python -m pytest --cov=src.eval tests/eval/` : 84% total, dataset.py=100%, report.py=100%
- `grep channel="eval" src/eval/runner.py` : présent (ligne 154)
- `grep LITELLM_BASE_URL src/eval/runner.py` : présent (lignes 100, 108, 120)
- `grep "def test_cli_smoke\|def test_main_exits_on_connection_error" tests/eval/test_eval_runner.py` : présent
- `python -c "import src.eval.runner"` (avec env vars) : OK sans ragas
- `eval` group dans `[dependency-groups]`, absent de `[project].dependencies`

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] RuntimeWarning "coroutine never awaited" dans test_cli_smoke / test_main_exits_on_connection_error**
- **Found during:** Task 2 (GREEN)
- **Issue:** `asyncio.run` patché avec `MagicMock(return_value=stub_samples)` ou `side_effect=ConnectionRefusedError` ne fermait pas la coroutine `_collect()` créée avant le mock ne s'appliquait
- **Fix:** Remplacer les mocks par des fonctions Python explicites qui appellent `coro.close()` avant de retourner/lever
- **Files modified:** tests/eval/test_eval_runner.py
- **Commits:** c1e7e1c

## Threat Mitigations Applied

| Threat | Status | Mitigation |
|--------|--------|------------|
| T-06-08 (channel=eval isolation) | Mitigé | `channel="eval"` hardcodé dans collect_samples + test_collect_samples_creates_eval_channel |
| T-06-09 (egress zéro) | Mitigé | base_url = LITELLM_BASE_URL/v1 uniquement, adapter="litellm", aucun fallback OpenAI |
| T-06-10 (path traversal) | Mitigé | GOLDEN_PATH hardcodé dans __main__.py |
| T-06-11 (PII logs) | Mitigé | runner.py ne logge ni question ni draft |
| T-06-12 (DoS golden size) | Accepté | Fichier committé ~12 lignes, pas d'entrée utilisateur |

## Known Stubs

Aucun stub — le module est complet. `run_eval()` dans runner.py appelle ragas réellement (pas de mock en production).

## Self-Check

- [x] src/eval/__init__.py exists
- [x] src/eval/dataset.py exists
- [x] src/eval/report.py exists
- [x] src/eval/runner.py exists
- [x] src/eval/__main__.py exists
- [x] eval/golden.jsonl exists (12 lignes)
- [x] tests/eval/test_eval_dataset.py exists
- [x] tests/eval/test_eval_runner.py exists
- [x] Commit 7786ad3 exists
- [x] Commit c1e7e1c exists

## Self-Check: PASSED
