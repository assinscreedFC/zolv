---
phase: 06-dashboard-eval
verified: 2026-06-11T00:00:00Z
status: human_needed
score: 10/10 must-haves verified (code complete; 6 human items pending)
human_verification:
  - test: "Onglet Dashboard dans la SPA admin — ouvrir /admin-inbox/, saisir la clé admin, cliquer l'onglet 'Dashboard'"
    expected: "Bascule de vue ; indicateur accent sous l'onglet actif (aria-current='page')"
    why_human: "Comportement visuel et interactif dans le navigateur — non testable programmatiquement sans Playwright"
  - test: "Cartes KPI — 2 StatCards visibles : 'Taux de résolution' (XX% + barre CSS verte) et 'Escalades' (count entier)"
    expected: "Chiffres cohérents avec la DB ; barre CSS proportionnelle au taux"
    why_human: "Rendu visuel CSS + cohérence données DB en navigateur"
  - test: "Sélecteur de période — changer 7 jours / 30 jours / Tout"
    expected: "Skeleton affiché pendant le rechargement, puis nouvelles valeurs sur les cartes"
    why_human: "Comportement dynamique (skeleton → données) observable uniquement en navigateur"
  - test: "Table conversations — colonnes ID (8 chars monospace) / Date / Statut / Aperçu ; badges ; filtres statut ; pagination"
    expected: "Badge 'Envoyée' (vert) pour auto_sent ; boutons Précédente/Suivante désactivés aux bornes ; filtres fonctionnels"
    why_human: "Rendu tableau et interactions de pagination/filtre nécessitent une UI en ligne"
  - test: "Isolation eval + langue — aucune conversation channel=eval dans la liste ni dans les stats ; 100% texte français"
    expected: "Zéro conversation d'éval visible ; aucun mot anglais dans l'UI"
    why_human: "Nécessite un navigateur connecté à une DB avec données réelles pour confirmer l'isolation visuelle"
  - test: "Éval RAGAS bout-en-bout — python -m src.eval contre eval/golden.jsonl avec LiteLLM/Infinity en service"
    expected: "eval/report.json produit avec faithfulness / answer_relevancy / context_precision ; table ASCII affichée"
    why_human: "Nécessite LiteLLM et Infinity en service (stack docker compose up) — non testable offline"
---

# Phase 06: Dashboard + Éval — Verification Report

**Phase Goal:** L'admin peut piloter l'agent (conversations, taux de résolution, escalades) et un éval offline RAGAS valide la qualité du pipeline sur un golden dataset (faithfulness, answer_relevancy, context_precision)
**Verified:** 2026-06-11
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|---------|
| 1 | L'admin peut lister toutes les conversations (tous statuts) via GET /admin/conversations avec filtre statut + pagination | ✓ VERIFIED | `src/routers/admin_dashboard.py` lignes 94-171 ; 18 tests intégration passants ; suite 160 passed |
| 2 | L'admin obtient taux de résolution + nombre d'escalades + total via GET /admin/stats sur une période (7d/30d/all) | ✓ VERIFIED | Formule `(auto_sent + resolved) / total * 100` ligne 83 ; période validée par regex `^(7d\|30d\|all)$` |
| 3 | Les deux endpoints exigent X-Admin-Key (401 sinon) | ✓ VERIFIED | `dependencies=[Depends(require_admin_key)]` sur le router ; tests `test_stats_requires_key` + `test_conversations_requires_key` verts |
| 4 | page_size > 100 est cappé à 100 (anti-DoS) | ✓ VERIFIED | `Query(20, ge=1, le=100)` + `min(page_size, PAGE_SIZE_MAX)` (double défense) ; `test_page_size_capped` vert |
| 5 | Les conversations channel='eval' n'apparaissent ni dans les stats ni dans la liste (ni dans le count, ni dans le fetch) | ✓ VERIFIED | `Conversation.channel != "eval"` premier filtre sur `count_q` ET `fetch_q` ; `test_conversations_count_excludes_eval` + `test_stats_excludes_eval_channel` verts |
| 6 | `python -m src.eval` évalue le pipeline RAG contre eval/golden.jsonl et produit un rapport avec faithfulness/answer_relevancy/context_precision | ✓ VERIFIED (code) | `src/eval/__main__.py` entry point complet ; `src/eval/runner.py` avec `run_eval()` ; test_cli_smoke vert offline |
| 7 | RAGAS est routé exclusivement sur LiteLLM/Infinity local (zéro egress) | ✓ VERIFIED | `base_url=f"{settings.LITELLM_BASE_URL}/v1"` lignes 108+120 de runner.py ; `adapter="litellm"` ; aucun fallback OpenAI |
| 8 | Les conversations créées pour l'éval portent channel='eval' (isolées du dashboard) | ✓ VERIFIED | `channel="eval"` hardcodé ligne 154 de runner.py ; `test_collect_samples_creates_eval_channel` vert |
| 9 | Le frontend affiche les KPIs + table via des composants React câblés au hook useDashboard | ✓ VERIFIED | `useDashboard.ts` fetch `/admin/stats` + `/admin/conversations` avec `X-Admin-Key` ; `DashboardView.tsx` câble StatCards + PeriodSelector + ConversationsTable ; `tsc --noEmit` clean ; `npm run build` vert (dist 157 kB) |
| 10 | StatusBadge supporte la variante auto_sent ("Envoyée") ; navigation par state React sans nouvelle dépendance npm | ✓ VERIFIED | `StatusBadge.tsx` union étendue à `"auto_sent"`, label `"Envoyée"` ; `App.tsx` state `view: "inbox" \| "dashboard"` ; zéro dépendance ajoutée |

**Score:** 10/10 truths verified (code level)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|---------|--------|---------|
| `src/routers/admin_dashboard.py` | Router GET /admin/stats + /admin/conversations, X-Admin-Key, agg SQL | ✓ VERIFIED | 172 lignes ; `router = APIRouter` présent ; `Conversation.channel != "eval"` sur count_q ET fetch_q |
| `tests/test_router_admin_dashboard.py` | Tests intégration DASH-01/02, seeds multi-statut/date, ≥120 lignes | ✓ VERIFIED | 631 lignes ; 18 tests ; inclut `test_conversations_count_excludes_eval` et `test_page_size_capped` |
| `src/eval/runner.py` | collect_samples + build_judge_llm + build_judge_embeddings + run_eval | ✓ VERIFIED | 204 lignes ; tous les symboles présents ; `channel="eval"` sur les conversations ; LITELLM_BASE_URL/v1 |
| `src/eval/dataset.py` | load_golden() avec validation question/ground_truth | ✓ VERIFIED | 44 lignes ; `def load_golden` ; ValueError sur JSON cassé/champs manquants/fichier vide |
| `src/eval/report.py` | write_report + print_table | ✓ VERIFIED | 56 lignes ; duck-typing (sans import ragas) ; barres █/░ |
| `src/eval/__main__.py` | Entry point CLI python -m src.eval | ✓ VERIFIED | 133 lignes ; `GOLDEN_PATH = Path("eval/golden.jsonl")` hardcodé ; `sys.exit(1)` sur ConnectionRefusedError |
| `eval/golden.jsonl` | ~12 questions FR + ground_truth | ✓ VERIFIED | 12 lignes ; questions FR sur support client (retour, compte, commande, remboursement, etc.) ; ground_truth non vide sur chaque ligne |
| `frontend/inbox/src/hooks/useDashboard.ts` | fetch /admin/stats + /admin/conversations, état period/filter/page | ✓ VERIFIED | 93 lignes ; `fetch('/admin/stats?period=...')` + `fetch('/admin/conversations?...')` avec `X-Admin-Key` ; reset page sur changement filtre/période |
| `frontend/inbox/src/components/StatCard.tsx` | KPI card number+label+barre CSS optionnelle | ✓ VERIFIED | 54 lignes ; loading skeleton (aria-busy) ; error state ("—") ; barre CSS proportionnelle |
| `frontend/inbox/src/components/ConversationsTable.tsx` | table conversations + filtre + pagination | ✓ VERIFIED | 165 lignes ; filtres statut role=group ; table sémantique thead/tbody ; pagination FR ; états loading/empty/error |
| `frontend/inbox/src/components/DashboardLayout.tsx` | nav tabs inbox/dashboard | ✓ VERIFIED | fichier existe ; utilisé dans App.tsx |
| `frontend/inbox/src/styles/dashboard.css` | layout dashboard (sans re-déclaration de tokens) | ✓ VERIFIED | 392 lignes (≥30) ; zéro occurrence de `:root` dans le fichier (aucune re-déclaration de token) |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `src/main.py` | `src/routers/admin_dashboard.py` | `app.include_router(admin_dashboard.router)` | ✓ WIRED | Ligne 58 de main.py ; import ligne 13 |
| `src/routers/admin_dashboard.py` | `Conversation` | `Conversation.channel != "eval"` sur count_q ET fetch_q | ✓ WIRED | Lignes 73 + 121 + 131 de admin_dashboard.py |
| `src/eval/runner.py` | `src/rag/pipeline.retrieve + src/agent/runner.run_agent` | `collect_samples` via slots patchables `_retrieve` / `_run_agent` | ✓ WIRED | Lignes 76-89 (lazy resolvers) ; appelés lignes 141-142 + 162 |
| `src/eval/runner.py` | `settings.LITELLM_BASE_URL` | `AsyncOpenAI(base_url=f'{LITELLM_BASE_URL}/v1')` | ✓ WIRED | Lignes 108 + 120 |
| `frontend/inbox/src/App.tsx` | `DashboardView` | state `view === "dashboard"` / `setView` | ✓ WIRED | Lignes 48, 90-95, 99 de App.tsx ; `useState<"inbox"\|"dashboard">` |
| `frontend/inbox/src/hooks/useDashboard.ts` | `/admin/stats + /admin/conversations` | `fetch` avec header `X-Admin-Key` | ✓ WIRED | Lignes 39 + 62 de useDashboard.ts |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|--------------|--------|--------------------|--------|
| `DashboardView.tsx` | `stats`, `conversations` | `useDashboard(adminKey)` → fetch `/admin/stats` + `/admin/conversations` | Oui — endpoints retournent des agrégats SQL réels depuis Postgres | ✓ FLOWING |
| `ConversationsTable.tsx` | `conversations` prop | `useDashboard` → `conversations.items` | Oui — données réelles, non hardcodées | ✓ FLOWING |
| `StatCard.tsx` (résolution) | `value`, `barPercent` | `stats.resolution_rate` depuis `/admin/stats` | Oui — calculé dynamiquement `(auto_sent + resolved) / total * 100` | ✓ FLOWING |
| `GET /admin/stats` | `total`, `resolved_count`, `escalated_count` | `func.count + case` agg SQL sur Conversation (channel != eval) | Oui — requête DB réelle, pas de return statique | ✓ FLOWING |
| `GET /admin/conversations` | `items`, `total` | `SELECT Conversation WHERE channel != eval` + preview Message | Oui — requête DB réelle | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| 18 tests intégration dashboard passent | `pytest tests/test_router_admin_dashboard.py` | 18 passed (suite complète : 160 passed, 3 skipped) | ✓ PASS |
| 17 tests eval offline passent | `pytest tests/eval/` | 17 passed (dont test_cli_smoke + test_main_exits_on_connection_error) | ✓ PASS |
| `eval` group dans pyproject sans polluer prod | grep pyproject | lignes 39-44 : groupe `[eval]` dans `[dependency-groups]`, absent de `[project].dependencies` | ✓ PASS |
| Module src.eval importable sans ragas | `import src.eval.runner` (sans groupe eval) | imports ragas lazy via `_get_*()` slots — module importable sans ragas | ✓ PASS |
| Build frontend sans erreur | `npx tsc --noEmit && npm run build` | 0 erreurs TypeScript ; dist/ produit (157.84 kB JS, 14.79 kB CSS) | ✓ PASS |
| eval RAGAS live (LiteLLM requis) | `python -m src.eval` avec docker compose | Non exécuté — nécessite LiteLLM/Infinity en service | ? SKIP → human |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|---------|
| DASH-01 | 06-01-PLAN, 06-03-PLAN | Admin peut voir la liste des conversations | ✓ SATISFIED | GET /admin/conversations (backend) + ConversationsTable câblée (frontend) |
| DASH-02 | 06-01-PLAN, 06-03-PLAN | Admin peut voir le taux de résolution et le nombre d'escalades | ✓ SATISFIED | GET /admin/stats formule (auto_sent+resolved)/total ; StatCards + PeriodSelector (frontend) |
| EVAL-01 | 06-02-PLAN | Une éval offline RAGAS tourne contre un golden dataset | ✓ SATISFIED (code) | `python -m src.eval` ; eval/golden.jsonl 12 Q FR ; 3 métriques RAGAS ; testable offline via mocks ; live RAGAS nécessite LiteLLM |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| Aucun | — | — | — | Pas de stub, pas de TODO bloquant, pas de return hardcodé vide dans les chemins de production |

Vérifications effectuées :
- Pas de `return null` / `return {}` / `return []` sans requête DB dans les endpoints dashboard
- Pas de `TODO` / `FIXME` dans les fichiers de production
- Pas de console.log dans le code frontend de production
- Pas de `:root` (re-déclaration token) dans dashboard.css
- Pas de `any` dans useDashboard.ts (typé StatsData/ConvsData/Period/StatusFilter)
- Clé admin jamais persistée en localStorage (passée en prop React — pattern T-05-21 maintenu)

### Human Verification Required

#### 1. Onglet Dashboard dans la SPA admin

**Test:** Ouvrir `/admin-inbox/`, saisir la clé admin (`ADMIN_API_KEY`), cliquer l'onglet "Dashboard"
**Expected:** Bascule de vue effective ; indicateur accent (2px solid `--z-accent`) sous l'onglet actif ; `aria-current="page"` sur l'onglet Dashboard
**Why human:** Comportement visuel et interactif dans le navigateur — non testable programmatiquement sans session Playwright

#### 2. Cartes KPI

**Test:** Observer les 2 StatCards dans la vue Dashboard
**Expected:** "Taux de résolution" affiche `XX%` + barre CSS verte proportionnelle au taux ; "Escalades" affiche un entier ; valeurs cohérentes avec les conversations en DB
**Why human:** Rendu CSS de la barre + cohérence des valeurs DB observable uniquement en navigateur

#### 3. Sélecteur de période

**Test:** Changer entre "7 jours", "30 jours" et "Tout"
**Expected:** Skeleton affiché pendant le rechargement, puis nouvelles valeurs sur les cartes ; bouton actif avec bg `--z-accent` et `aria-pressed="true"`
**Why human:** Comportement dynamique (skeleton → données) et style d'état actif nécessitent un navigateur

#### 4. Table conversations

**Test:** Observer la table, cliquer les filtres statut, utiliser la pagination
**Expected:** Colonnes ID (8 chars monospace) / Date / Statut / Aperçu ; badge "Envoyée" (vert, `--z-success`) pour `auto_sent` ; boutons Précédente/Suivante désactivés (`aria-disabled`) aux bornes ; filtres fonctionnels
**Why human:** Rendu tableau et interactions de pagination/filtre observable uniquement en navigateur

#### 5. Isolation eval + langue

**Test:** Vérifier que aucune conversation `channel=eval` n'apparaît dans la liste ou les stats ; vérifier que tout le texte est en français
**Expected:** Zéro ligne eval visible ; zero texte anglais dans l'UI Dashboard
**Why human:** Nécessite un navigateur connecté à une DB avec des données réelles (dont des conversations eval pour valider l'exclusion visuelle)

#### 6. Éval RAGAS bout-en-bout

**Test:** Démarrer le stack (`docker compose up`), puis exécuter `python -m src.eval`
**Expected:** Programme charge `eval/golden.jsonl` (12 questions), exécute le pipeline RAG + agent pour chacune, score via LiteLLM/Infinity, produit `eval/report.json` avec `faithfulness` / `answer_relevancy` / `context_precision` et affiche une table ASCII
**Why human:** Nécessite LiteLLM et Infinity en service (stack Docker) — impossible à tester offline sans les services réels

### Gaps Summary

Aucun gap bloquant identifié. L'ensemble du code est complet, testé (160 passed, 86% couverture globale, 81% sur admin_dashboard.py, 100% sur dataset.py et report.py), et câblé.

Les 6 items en human_verification correspondent exactement au checkpoint Plan 06-03 Task 5 que l'utilisateur a explicitement différé (06-HUMAN-UAT.md), plus la vérification live RAGAS qui nécessite le stack Docker. Ces items ne sont pas des gaps de code — ils sont des confirmations visuelles/de service.

---

_Verified: 2026-06-11_
_Verifier: Claude (gsd-verifier)_
