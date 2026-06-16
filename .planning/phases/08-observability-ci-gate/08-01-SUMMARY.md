---
phase: 08-observability-ci-gate
plan: "01"
subsystem: observability
tags: [otel, pii-scrub, tracing, litellm, zero-egress, rgpd]
dependency_graph:
  requires: []
  provides: [src/observability.py, setup_tracing, PIIScrubSpanProcessor, register_litellm_callbacks]
  affects: [src/main.py (Plan 02 branch), src/agent/graph.py (Plan 02 wrappers)]
tech_stack:
  added:
    - opentelemetry-sdk>=1.34,<2
    - opentelemetry-exporter-otlp-proto-http>=1.34,<2
    - deepeval==4.0.6 (groupe eval)
  patterns:
    - lazy-slot patchable (pattern src/eval/runner.py)
    - duck-typing SpanProcessor avec _on_ending pour OTel SDK 1.40+
    - APPEND jamais assign sur litellm.success_callback (Pitfall 4)
key_files:
  created:
    - src/observability.py
    - tests/test_observability/__init__.py
    - tests/test_observability/test_pii_scrub.py
    - tests/test_observability/test_tracing.py
    - tests/test_observability/test_local_export.py
  modified:
    - pyproject.toml
    - .env.example
decisions:
  - "PIIScrubSpanProcessor duck-typed (pas d'héritage module-level) — importable sans [obs] en production"
  - "_on_ending() implémenté en plus de on_end() — OTel SDK 1.40+ appelle _on_ending avant finalisation (mutable Span)"
  - "Zéro egress par défaut — OTLPSpanExporter attaché uniquement si OTEL_EXPORTER_OTLP_ENDPOINT non vide"
  - "Pas de langfuse en v2.0 — LOCAL-ONLY décidé CONTEXT.md, LangfuseSpanProcessor différé v2.1 (OBS-05)"
metrics:
  duration_minutes: 10
  completed_date: "2026-06-16"
  tasks_completed: 2
  files_modified: 7
---

# Phase 08 Plan 01: Observability Foundation Summary

**One-liner:** TracerProvider local-only zéro egress avec PIIScrubSpanProcessor (OTel SDK 1.42 duck-typing) et callback LiteLLM pour injection tokens/coût dans les spans.

## What Was Built

Fondation traçage souveraine (zéro egress) pour Zolv v2.0 :

- `src/observability.py` : module importable sans le groupe `[obs]` (imports lazy via slots patchables, pattern `src/eval/runner.py`)
- `PIIScrubSpanProcessor` : redacte email/ORDER_ID/phone AVANT export via `_on_ending()` (OTel SDK 1.40+ hook, span encore mutable)
- `setup_tracing()` : crée TracerProvider avec scrubber en premier, zéro egress par défaut
- `register_litellm_callbacks()` : injecte `gen_ai.usage.input_tokens/output_tokens/cost_usd` via APPEND (jamais assign)
- Groupes `[obs]` et `[eval]+deepeval` déclarés dans `pyproject.toml`
- 7 tests OBS-01/OBS-02/zéro egress verts

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 0 | Wave 0 RED tests + dépendances | 13576d7 | pyproject.toml, .env.example, 4 fichiers test |
| 1 | src/observability.py implémentation | 8e455dd | src/observability.py |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] _on_ending() requis pour OTel SDK 1.40+**
- **Found during:** Task 1 (première exécution tests)
- **Issue:** OTel SDK 1.42.x appelle `_on_ending(span)` avant `on_end(ReadableSpan)`. Le duck-typing sans `_on_ending` levait `AttributeError: 'PIIScrubSpanProcessor' object has no attribute '_on_ending'`
- **Fix:** Ajout de `_on_ending(self, span)` appelant `_scrub_span_attributes()` — méthode interne partagée avec `on_end()`. Les deux hooks sont implémentés pour compatibilité SDK 1.34–1.42+.
- **Files modified:** `src/observability.py`
- **Commit:** inclus dans `8e455dd`

## Decisions Made

1. **_on_ending + on_end dual hook** — OTel SDK 1.40+ utilise `_on_ending` (span mutable) avant `on_end` (ReadableSpan). Implémenter les deux garantit la compatibilité SDK 1.34-1.42+ sans héritage module-level.
2. **Zéro egress par défaut** — `OTLPSpanExporter` attaché uniquement si `OTEL_EXPORTER_OTLP_ENDPOINT` non vide. Garanti par `test_no_otlp_exporter_without_endpoint`.
3. **Pas de langfuse v2.0** — LOCAL-ONLY décidé (CONTEXT.md). `LangfuseSpanProcessor` différé v2.1 (OBS-05). Aucun import langfuse dans `src/observability.py`.
4. **deepeval==4.0.6 ajouté au groupe [eval]** — Plan demandait d'APPEND (pas écraser) — groupe eval existant conservé avec ragas.

## Known Stubs

Aucun stub bloquant. `setup_tracing()` retourne `None` si `[obs]` non installé — comportement intentionnel pour prod sans tracing (documenté, Plan 02 y branchera `main.py`).

## Threat Flags

Aucun nouveau threat surface introduit au-delà du threat model du plan (T-08-09, T-08-10, T-08-11 mitigés).

## Self-Check: PASSED

- [x] `src/observability.py` existe
- [x] `tests/test_observability/test_pii_scrub.py` existe
- [x] `tests/test_observability/test_tracing.py` existe
- [x] `tests/test_observability/test_local_export.py` existe
- [x] Commit `13576d7` existe (Task 0)
- [x] Commit `8e455dd` existe (Task 1)
- [x] 7 tests verts (`python -m pytest tests/test_observability/ -q`)
- [x] `python -c "import src.observability"` réussit sans [obs]
- [x] `grep "success_callback.append" src/observability.py` matche
- [x] `grep -i langfuse src/observability.py` retourne uniquement un commentaire (pas d'import)
