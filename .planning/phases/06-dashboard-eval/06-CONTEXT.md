# Phase 6: Dashboard + éval - Context

**Gathered:** 2026-06-11
**Status:** Ready for planning
**Mode:** Smart discuss (autonomous) — 3 grey areas, all recommended answers accepted

<domain>
## Phase Boundary

L'admin pilote l'agent depuis un dashboard (liste des conversations + statut, taux de
résolution, nombre d'escalades sur une période) et une **éval offline RAGAS** valide la
qualité du pipeline RAG sur un golden dataset (faithfulness, answer relevancy, context
precision).

Couvre DASH-01, DASH-02, EVAL-01. **N'inclut PAS** l'observabilité Langfuse/traces (OBS-01),
le gate CI DeepEval (OBS-02), le LLM-as-judge runtime (OBS-03) — tous v1. Dernière phase du
milestone v0.
</domain>

<decisions>
## Implementation Decisions

### GA1 — Dashboard data & API (DASH-01, DASH-02)
- **Surface** : étendre la SPA admin existante (`frontend/inbox/`, Phase 5) avec une vue Dashboard (2e route, même toolchain Vite/React + mêmes tokens). Pas de 3e app.
- **Liste conversations** : nouvel endpoint `GET /admin/conversations` (filtre par statut, pagination) — distinct de `/admin/inbox` (qui ne liste que les escaladées).
- **Métriques** : nouvel endpoint `GET /admin/stats` — agrégation SQL côté serveur (pas de calcul front sur des listes partielles).
- **Taux de résolution** = `(auto_sent + resolved) / total` sur une période (param `period` : 7j / 30j / all). Nombre d'escalades = count(status=escalated) sur la période.

### GA2 — Éval RAGAS (EVAL-01)
- **Forme** : commande **CLI** (`python -m src.eval`) → rapport JSON (`eval/report.json`) + table imprimée. Métriques : **faithfulness, answer_relevancy, context_precision**.
- **Golden dataset** : petit set FR curé commité (`eval/golden.jsonl`, ~10-15 questions) sur les sujets de la KB seedée (FAQ, retours, CGV…).
- **Juge LLM + embeddings** : RAGAS routé sur le **même stack LiteLLM / Infinity** (BYO clé, souverain, zéro egress) — pas d'appel OpenAI direct.
- **Gate CI** : **non en v0** — le rapport est informatif. Le gate DeepEval bloquant (OBS-02) est explicitement v1.

### GA3 — Dashboard UX (DASH-01/02)
- **Vue** : onglet/route Dashboard dans la SPA admin existante.
- **Composants** : table des conversations (badges de statut + filtre) + cartes de stats (taux de résolution %, nombre d'escalades) + sélecteur de période.
- **Graphiques** : **chiffres + cartes seulement** — pas de librairie de charting (zéro dépendance/egress en plus). Une barre CSS simple tolérée.
- **Design** : réutiliser les tokens du `05-UI-SPEC.md` (même design system) — pas de nouveau système.

### Claude's Discretion
- Schéma exact des réponses `/admin/conversations` et `/admin/stats` (champs, pagination cursor vs offset).
- Pins exacts RAGAS + deps (ragas, datasets, langchain) compatibles Python 3.13 ; wiring LiteLLM↔RAGAS (LangchainLLMWrapper / embeddings).
- Contenu précis du golden dataset (questions/ground-truth).
- Découpage du module `src/eval/` (loader dataset, runner RAGAS, report writer) et du router dashboard.
- Bornes/format du sélecteur de période ; tri/filtre par défaut de la table.
- Intégration de la dépendance RAGAS au Docker (image principale vs extra optionnel `[eval]`).
</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `frontend/inbox/` (Phase 5) — SPA Vite/React + tokens UI-SPEC ; ajouter une route Dashboard.
- `src/routers/admin_inbox.py`, `src/routers/admin_auth.py` — pattern endpoint admin X-Admin-Key ; ajouter `/admin/conversations` + `/admin/stats`.
- `src/models/conversation.py` — `status` (open/auto_sent/escalated/resolved) + `created_at` → base des agrégations stats.
- `src/models/message.py` (migration 0005) — historique conversations.
- `src/rag/pipeline.py::retrieve()` — l'éval RAGAS appelle le pipeline pour produire contexts+réponses sur le golden dataset.
- `src/agent/runner.py::run_agent()` — peut servir à générer les réponses agent pour l'éval bout-en-bout.
- `src/config.py` — LiteLLM/Infinity base URLs + clés ; RAGAS réutilise ces settings.
- LiteLLM déjà routé (embeddings bge-m3, rerank, LLM classify/draft) — RAGAS branché dessus.

### Established Patterns
- Endpoints admin sous `src/routers/`, X-Admin-Key, bornes, montés dans `src/main.py`.
- Tests pytest sur **vrai Postgres** (no DB mock) ; LLM/HTTP mockés via pytest_httpx ; agrégations testées avec données seedées.
- Migrations Alembic typées (aucune nouvelle migration probable — stats lisent l'existant ; vérifier si un index sur `conversations.created_at`/`status` aide).
- CLI : `python -m module` (cf. worker Arq).

### Integration Points
- `src/routers/admin_dashboard.py` (ou étendre admin_inbox) : `/admin/conversations`, `/admin/stats`.
- `src/eval/` : dataset loader + RAGAS runner + report ; entrée `python -m src.eval`.
- `eval/golden.jsonl` : golden dataset commité.
- `frontend/inbox/` : route + composants Dashboard.
- `src/main.py` : monter le router dashboard.
- `pyproject.toml` : deps RAGAS (idéalement extra optionnel `[eval]`).
</code_context>

<specifics>
## Specific Ideas

- Souveraineté : RAGAS juge via LiteLLM/Infinity local, zéro egress — non-négociable.
- Le dashboard réutilise strictement le design system Phase 5 (cohérence + pas de nouvelle toolchain).
- Éval informative en v0 (pas de gate bloquant) — cohérent avec « revenu/dogfooding avant la rigueur CI ».
- Dernière phase v0 : après, lifecycle milestone (audit → complete → cleanup).
</specifics>

<deferred>
## Deferred Ideas

- Observabilité Langfuse + traces + alertes de dérive (OBS-01) — v1.
- Gate CI DeepEval bloquant (OBS-02) — v1.
- LLM-as-judge échantillon runtime (OBS-03) — v1.
- Graphiques/tendances avancés, export CSV, multi-tenant dashboard — au-delà v0.
</deferred>
