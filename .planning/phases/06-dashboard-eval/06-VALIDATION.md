---
phase: 06
slug: dashboard-eval
status: ready
nyquist_compliant: true
wave_0_complete: false
created: 2026-06-11
---

# Phase 06 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio 0.24 (backend) ; tsc 5.9 + vite 5.4 build (frontend) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` ; `frontend/inbox/tsconfig.json` |
| **Quick run command** | `rtk pytest tests/test_router_admin_dashboard.py tests/eval/ -x` |
| **Full suite command** | `rtk pytest --cov=src --cov-report=term-missing` |
| **Estimated runtime** | ~30 seconds (backend) ; ~15s (frontend build) |

---

## Sampling Rate

- **After every task commit:** Run the quick run command (backend) or `cd frontend/inbox && npx tsc --noEmit` (frontend tasks)
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite green + coverage ≥ 80% + `npm run build` green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

> **File Exists legend:**
> `❌ W0` = test file does not yet exist; a Wave-0 RED test task (Task 1 of the plan) creates it.
> `✅ src` = an **existing source file to modify** (frontend). Frontend tasks have **no RED test file** — they use `tsc --noEmit` (and `npm run build`) as the automated verify, not a pytest RED→GREEN cycle.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | DASH-01, DASH-02 | T-06-01..07 | Tests RED : auth 401, page_size cap, period allowlist, eval channel exclu (count ET fetch) | integration | `rtk pytest tests/test_router_admin_dashboard.py -x` | ❌ W0 | ⬜ pending |
| 06-01-02 | 01 | 1 | DASH-01, DASH-02 | T-06-01..07 | GREEN : require_admin_key, WHERE channel != eval (count_q + fetch q), agg SQL | integration | `rtk pytest tests/test_router_admin_dashboard.py -x` | ❌ W0 | ⬜ pending |
| 06-01-03 | 01 | 1 | DASH-01, DASH-02 | T-06-02,07 | Couverture branches (total 0, page hors limites, preview None) | integration | `rtk pytest --cov=src.routers.admin_dashboard --cov-report=term-missing tests/test_router_admin_dashboard.py` | ❌ W0 | ⬜ pending |
| 06-02-01 | 02 | 2 | EVAL-01 | T-06-08,10,11 | Tests RED offline : load_golden validation, channel=eval, base_url/v1, test_cli_smoke, test_main_exits_on_connection_error | unit | `rtk pytest tests/eval/ -x` | ❌ W0 | ⬜ pending |
| 06-02-02 | 02 | 2 | EVAL-01 | T-06-08,09,10 | GREEN : channel="eval" (session par question), LITELLM_BASE_URL/v1, adapter litellm, imports lazy, sys.exit(1) si LiteLLM injoignable | unit | `rtk pytest tests/eval/ -x` | ❌ W0 | ⬜ pending |
| 06-02-03 | 02 | 2 | EVAL-01 | T-06-12 | golden.jsonl ≥ 10 Q FR valides, couverture dataset/report ≥ 80% | unit | `rtk pytest --cov=src.eval --cov-report=term-missing tests/eval/` | ❌ W0 | ⬜ pending |
| 06-03-01 | 03 | 2 | DASH-01, DASH-02 | T-06-13 | StatusBadge auto_sent, types, App view state, adminKey en prop (pas localStorage) | build | `cd frontend/inbox && npx tsc --noEmit` | ✅ src | ⬜ pending |
| 06-03-02a | 03 | 2 | DASH-01, DASH-02 | T-06-13,14 | Primitives : useDashboard fetch X-Admin-Key, StatCard + PeriodSelector UI-SPEC | build | `cd frontend/inbox && npx tsc --noEmit` | ✅ src | ⬜ pending |
| 06-03-02b | 03 | 2 | DASH-01, DASH-02 | T-06-14,15 | Composition : ConversationsTable (filtres/pagination/états) + DashboardView câblée | build | `cd frontend/inbox && npx tsc --noEmit` | ✅ src | ⬜ pending |
| 06-03-04 | 03 | 2 | DASH-01, DASH-02 | T-06-16 | dashboard.css sans re-déclaration token, zéro nouvelle dep, build OK | build | `cd frontend/inbox && npx tsc --noEmit && npm run build` | ✅ src | ⬜ pending |
| 06-03-05 | 03 | 2 | DASH-01, DASH-02 | T-06-13..16 | Checkpoint humain : rendu visuel + bascule onglets + cartes + table + FR only | manual | (checkpoint:human-verify — pas d'automated) | ✅ src | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_router_admin_dashboard.py` — stubs RED pour DASH-01 + DASH-02 (vrai Postgres, seeds multi-statut/date, eval channel exclu count+fetch) — créé en 06-01 Task 1
- [ ] `tests/conftest.py` — patch `admin_dashboard.async_session_factory` NullPool (même pattern inbox) — étendu en 06-01 Task 1
- [ ] `tests/eval/__init__.py` — package marker — créé en 06-02 Task 1
- [ ] `tests/eval/test_eval_dataset.py` — stubs RED pour load_golden() — créé en 06-02 Task 1
- [ ] `tests/eval/test_eval_runner.py` — stubs RED runner/report/CLI (mock RAGAS ; inclut test_cli_smoke + test_main_exits_on_connection_error) — créé en 06-02 Task 1
- [ ] `eval/golden.jsonl` — donnée (pas un test) — créé en 06-02 Task 3

Framework déjà installé (pytest/pytest-asyncio/pytest-cov dans dev ; tsc/vite dans frontend). Groupe `[eval]` (ragas) optionnel installé via `uv sync --group eval`.

> **Note frontend (Plan 06-03) :** aucune entrée Wave 0. Les tâches frontend modifient/créent des fichiers source TypeScript et sont vérifiées par `tsc --noEmit` (et `npm run build`), pas par un fichier de test RED. La colonne "File Exists" affiche `✅ src` (fichier source existant à modifier ou à créer dans l'arbo existante), à ne pas confondre avec un test Wave 0.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Bascule onglets inbox↔dashboard + cohérence visuelle Phase 5 | DASH-01, DASH-02 | Rendu visuel + interaction navigateur non scriptés en v0 (pas de Playwright dans cette phase) | Build inbox, ouvrir /admin-inbox, saisir clé admin, cliquer onglet Dashboard, vérifier cartes/table/filtres/pagination + absence conversations channel=eval (checkpoint 06-03 Task 5) |
| `python -m src.eval` produit eval/report.json contre LiteLLM réel | EVAL-01 | Nécessite le stack Docker (LiteLLM/Infinity) en marche — non disponible en CI offline | `docker compose up` puis `uv run --group eval python -m src.eval` ; vérifier eval/report.json + table avec les 3 métriques. Le runner est testé offline (mock) automatiquement (dont test_cli_smoke) ; le run réel reste manuel/dogfooding. |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies (frontend : tsc/build ; checkpoint : manuel par design)
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references (test files créés en Task 1 de chaque plan backend ; frontend sans Wave 0 par design)
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-06-11
</content>
