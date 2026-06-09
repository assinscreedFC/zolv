---
phase: 01-fondation-infra
plan: 02
subsystem: infra
tags: [alembic, pgvector, migrations, async, sqlalchemy]

requires:
  - "01-01: src/models/Base + src/config/settings"

provides:
  - "Stack Alembic async fonctionnelle (env.py lit settings, NullPool, type vector enregistré)"
  - "Migration baseline 0001 — CREATE EXTENSION IF NOT EXISTS vector (idempotente)"
  - "alembic.ini sans credentials (T-02-01 mitigé)"
  - "alembic history: graphe de révisions cohérent"
  - "2 tests pytest validant la révision metadata et l'idempotence"

affects: [01-03, phase-02, phase-03, phase-04, phase-05, phase-06]

tech-stack:
  added:
    - "alembic==1.18.4 (déjà en deps plan 01 — activé ici)"
    - "pgvector.sqlalchemy.Vector enregistré dans ischema_names"
  patterns:
    - "Alembic async: async_engine_from_config + NullPool dans env.py"
    - "URL DB injectée via config.set_main_option depuis settings.DATABASE_URL"
    - "Type vector enregistré avant context.configure (Pitfall 3 évité)"
    - "IF NOT EXISTS dans upgrade + downgrade (idempotence Pitfall 2)"

key-files:
  created:
    - "alembic.ini — script_location=alembic, sqlalchemy.url commenté (pas de credentials)"
    - "alembic/env.py — async_engine_from_config + NullPool + type vector + settings.DATABASE_URL"
    - "alembic/script.py.mako — template de génération de révisions"
    - "alembic/README — généré par alembic init"
    - "alembic/versions/0001_init.py — CREATE EXTENSION IF NOT EXISTS vector"
    - "tests/test_migrations.py — 2 tests: revision metadata + idempotence"
  modified: []

decisions:
  - "alembic init -t async plutôt que init standard: template async pré-câblé (async_engine_from_config déjà présent)"
  - "sqlalchemy.url commenté dans alembic.ini (pas supprimé): alerte claire sur l'intention, évite les confusions futures"
  - "Tests sans DB réelle: valident la structure et l'idempotence textuellement — le vrai upgrade head est vérifié en smoke plan 03"

metrics:
  duration: 12min
  completed: 2026-06-09
---

# Phase 01 Plan 02: Alembic async + Migration baseline pgvector Summary

**Stack Alembic async avec env.py injectant settings.DATABASE_URL, type vector enregistré dans ischema_names, NullPool one-shot, et migration baseline idempotente activant pgvector via CREATE EXTENSION IF NOT EXISTS vector**

## Performance

- **Duration:** 12 min
- **Started:** 2026-06-09T15:10:00Z
- **Completed:** 2026-06-09T15:22:00Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- Scaffold Alembic async généré (`alembic init -t async`) : `alembic.ini`, `env.py`, `script.py.mako`, `alembic/versions/`
- `alembic/env.py` remplacé par le pattern async du RESEARCH (Pattern 3) : imports `src.models.Base` + `src.config.settings`, `set_main_option` pour l'URL, type `vector` enregistré avant `context.configure`, `NullPool` pour le script one-shot
- `alembic.ini` : `sqlalchemy.url` hardcodée supprimée (T-02-01 mitigé) — commentaire explicatif à la place
- Migration `0001_init.py` créée manuellement (pas d'autogenerate — aucune table en phase 1) avec `CREATE EXTENSION IF NOT EXISTS vector` (idempotence T-02-02) et `DROP EXTENSION IF EXISTS vector` dans downgrade
- `alembic history` : révision `0001` listée sans erreur de config (`<base> -> 0001 (head)`)
- 2 tests pytest : `test_baseline_revision_metadata` (revision=="0001", down_revision==None) + `test_baseline_is_idempotent` (IF NOT EXISTS présent dans le source)
- Suite complète : 7 tests verts (5 plan 01 + 2 nouveaux)

## Task Commits

1. **Task 1: Alembic async init + env.py** - `8e0b632` (feat)
2. **Task 2: Migration baseline pgvector + tests** - `a2c6c11` (feat)

## Files Created/Modified

- `alembic.ini` — script_location=alembic, sqlalchemy.url commenté (T-02-01)
- `alembic/env.py` — async_engine_from_config, NullPool, type vector, settings.DATABASE_URL
- `alembic/script.py.mako` — template de révisions Alembic
- `alembic/README` — généré par alembic init
- `alembic/versions/0001_init.py` — migration baseline pgvector idempotente
- `tests/test_migrations.py` — 2 tests revision metadata + idempotence

## Decisions Made

- **alembic init -t async** : template async déjà pré-câblé avec `async_engine_from_config` et `NullPool` — moins de code à écrire, moins d'erreurs
- **sqlalchemy.url commenté** (pas supprimé) dans `alembic.ini` : intention claire, pas de confusion future sur pourquoi la clé est absente
- **Tests sans DB réelle** : valident structure et idempotence sans Postgres — le vrai `upgrade head` est un smoke test plan 03 via `docker compose run --rm migrate`

## Deviations from Plan

None — plan exécuté exactement tel qu'écrit.

## Known Stubs

None — aucun stub dans ce plan. La migration baseline est complète et testée.

## Threat Flags

Aucune nouvelle surface de sécurité introduite par ce plan au-delà de ce qui est couvert par le threat model T-02-01 et T-02-02 (mitigés).

## Next Phase Readiness

- **Plan 03 (Docker Compose)** : peut exécuter `uv run alembic upgrade head` depuis le service `migrate` one-shot — `alembic history` valide le graphe
- **Phases 2+** : le type `vector` est enregistré dans `ischema_names`, autogenerate fonctionnera pour les tables vectorielles futures
- **Aucun bloqueur**

## Self-Check: PASSED

- `alembic.ini` existe: FOUND
- `alembic/env.py` existe: FOUND
- `alembic/script.py.mako` existe: FOUND
- `alembic/versions/0001_init.py` existe: FOUND
- `tests/test_migrations.py` existe: FOUND
- `async_engine_from_config` dans env.py: FOUND
- `NullPool` dans env.py: FOUND
- `ischema_names['vector']` dans env.py: FOUND
- `set_main_option` dans env.py: FOUND
- `CREATE EXTENSION IF NOT EXISTS vector` dans 0001_init.py: FOUND
- Commit `8e0b632` existe: FOUND
- Commit `a2c6c11` existe: FOUND
- 7 tests verts: PASSED

---
*Phase: 01-fondation-infra*
*Completed: 2026-06-09*
