---
phase: 08-observability-ci-gate
plan: "02"
subsystem: observability
tags: [otel, spans, langgraph, node-instrumentation, lifespan, obs-01]
dependency_graph:
  requires: [src/observability.py (Plan 01)]
  provides: [src/agent/graph.py instrumented, src/main.py lifespan wired, tests/test_observability/test_node_spans.py]
  affects: [src/agent/graph.py, src/main.py]
tech_stack:
  added: []
  patterns:
    - module-level _tracer = get_tracer() (no-op safe sans provider)
    - provider.get_tracer() direct pour tests — contourne set_tracer_provider restriction OTel
    - monkeypatch _tracer dans graph_mod pour tests isolés sans polluer le provider global
key_files:
  created:
    - tests/test_observability/test_node_spans.py
  modified:
    - src/agent/graph.py
    - src/main.py
decisions:
  - "provider.get_tracer() direct dans tests — OTel interdit set_tracer_provider une seconde fois dans le même process"
  - "Wrappers session is not None remplacent functools.partial par wrappers async instrumentés — signature retrieve_node(state, session=session) préservée"
  - "monkeypatch graph_mod._tracer isolé par test — pas de pollution entre tests (fixture autouse supprimée car redondante)"
metrics:
  duration_minutes: 37
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_modified: 3
---

# Phase 08 Plan 02: Node Span Instrumentation Summary

**One-liner:** 5 nœuds LangGraph instrumentés avec `start_as_current_span` + `node.name`, lifespan FastAPI câblé `setup_tracing`/`shutdown_tracing`, test OBS-01 vert via tracer isolé par provider direct.

## What Was Built

Instrumentation des wrappers de nœuds du graphe LangGraph (sans modifier le code des nœuds) :

- `src/agent/graph.py` : `_tracer = _otel_trace.get_tracer("zolv.agent")` au module-level (no-op si aucun provider). Les 5 wrappers (classify, retrieve, draft, guardrail, decide) enveloppent chaque appel de nœud avec `_tracer.start_as_current_span(node_name)` + `span.set_attribute("node.name", node_name)`. Les branches `session is not None` remplacent `functools.partial` par des wrappers async instrumentés.
- `src/main.py` : `setup_tracing()` appelé dans le lifespan après `channel_registry.register_defaults()`, résultat stocké dans `app.state.otel_provider`. `shutdown_tracing()` appelé avant `close_checkpointer()` au lifespan exit.
- `tests/test_observability/test_node_spans.py` : 3 tests OBS-01 — `test_classify_span_emitted`, `test_all_five_nodes_named`, `test_graph_import_without_obs`.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 0 | RED test_node_spans.py (OBS-01) | 27b0fc5 | tests/test_observability/test_node_spans.py |
| 1 | Instrumenter graph.py + wiring lifespan (GREEN) | ff1f956 | src/agent/graph.py, src/main.py, tests/test_observability/test_node_spans.py |
| 2 | Garde anti-régression suite complète | — | (vérification — aucun fichier modifié) |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] OTel set_tracer_provider interdit une deuxième fois dans le même process**
- **Found during:** Task 1 (exécution tests — `test_all_five_nodes_named` échouait avec span_names vide)
- **Issue:** OTel logue "Overriding of current TracerProvider is not allowed" au deuxième appel à `trace.set_tracer_provider()` dans le même process. Le second test recevait le provider du premier test, pas le sien propre.
- **Fix:** Utiliser `provider.get_tracer("zolv.agent")` directement (pas via `trace.get_tracer()`) et monkeypatching `graph_mod._tracer` pour injecter le tracer isolé de chaque test. Aucune restriction OTel sur `provider.get_tracer()`.
- **Files modified:** `tests/test_observability/test_node_spans.py` (fixture `reset_tracer_provider` supprimée, helper `_make_tracer_with_exporter()` ajouté)
- **Commit:** ff1f956

## Decisions Made

1. **provider.get_tracer() direct dans tests** — OTel 1.x interdit `set_tracer_provider()` une deuxième fois par process (warning + silently ignored). Chaque test crée son propre `TracerProvider` et appelle `provider.get_tracer()` directement, puis monkeypatche `graph_mod._tracer`. Garantit l'isolation sans contrainte globale.
2. **functools.partial remplacé par wrappers async instrumentés** — pour les branches `session is not None`, `functools.partial(_retrieve_mod.retrieve_node, session=session)` est remplacé par un wrapper async `_retrieve_wrapper_s` qui appelle `retrieve_node(state, session=session)` à l'intérieur d'un span. Préserve la signature d'appel exacte attendue par les tests existants.

## Known Stubs

Aucun stub. Toutes les données de span (node.name, agent.intent) sont des valeurs réelles issues de l'exécution des nœuds.

## Threat Flags

Aucun nouveau threat surface au-delà du threat model du plan (T-08-12 mitigé : seuls `node.name` et `agent.intent` posés, jamais le message client ni le draft).

## Self-Check: PASSED

- [x] `src/agent/graph.py` contient `_tracer` au module-level
- [x] `grep -c "start_as_current_span" src/agent/graph.py` retourne 7 (>=5 requis)
- [x] `grep -c 'set_attribute("node.name"' src/agent/graph.py` retourne 7 (>=5 requis)
- [x] `grep "setup_tracing()" src/main.py` matche
- [x] `grep "shutdown_tracing" src/main.py` matche
- [x] `python -c "import src.agent.graph; import src.main"` réussit
- [x] `python -m pytest tests/test_observability/test_node_spans.py -q` : 3 tests verts
- [x] `python -m pytest tests/test_observability/ -q` : 10 tests verts (Plan 01 + Plan 02)
- [x] Commit `27b0fc5` existe (Task 0 RED)
- [x] Commit `ff1f956` existe (Task 1 GREEN)
- [x] Aucun fichier de test pré-existant modifié (git diff --stat confirme seuls test_node_spans.py modifié dans tests/)
