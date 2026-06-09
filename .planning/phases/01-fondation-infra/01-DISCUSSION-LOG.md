# Phase 1: Fondation infra - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-09
**Phase:** 01-fondation-infra
**Areas discussed:** Stratégie migrations, LiteLLM + config secrets, Healthcheck + DX

---

## Sélection des axes

| Option | Description | Selected |
|--------|-------------|----------|
| Structure repo + tooling | Layout monorepo + gestionnaire deps Python (uv) | |
| Stratégie migrations | Alembic auto-apply vs service migrate dédié | ✓ |
| LiteLLM + config secrets | Proxy container vs library, gestion .env | ✓ |
| Healthcheck + DX | /healthz shallow vs deep, confort dev | ✓ |

**Notes :** Structure repo non retenue → déléguée à la discrétion de Claude (uv + layout api/worker/widget/ee documenté dans CONTEXT).

---

## Stratégie migrations

| Option | Description | Selected |
|--------|-------------|----------|
| Service migrate dédié | One-shot Alembic avant api/worker (depends_on), boot déterministe | ✓ |
| Auto-apply au startup API | `alembic upgrade head` dans l'entrypoint API | |

**User's choice:** Service migrate dédié
**Notes:** Évite races si scaling horizontal ; échec migration = stack ne démarre pas.

---

## LiteLLM

| Option | Description | Selected |
|--------|-------------|----------|
| Proxy container + config.yaml | Service séparé, API OpenAI-compatible, providers préconfig, BYO key env | ✓ |
| Library in-process | Import litellm dans l'app, pas de container | |

**User's choice:** Proxy container + config.yaml
**Notes:** Verrouillé section 0 du cahier ("LiteLLM Proxy"). Providers OpenAI+Anthropic.

---

## Config / secrets

| Option | Description | Selected |
|--------|-------------|----------|
| .env racine + pydantic-settings | Un .env, .env.example versionné, validation fail-fast au startup | ✓ |
| .env par service | Un .env par service api/worker/litellm | |

**User's choice:** .env racine + pydantic-settings

---

## Healthcheck

| Option | Description | Selected |
|--------|-------------|----------|
| Split liveness/readiness | /healthz shallow (200) + /readyz deep (DB+Redis) | ✓ |
| /healthz shallow seul | Juste 200 si process vivant | |

**User's choice:** Split liveness/readiness
**Notes:** /healthz 200 satisfait le critère de succès ; /readyz sert aux depends_on compose.

---

## Claude's Discretion

- Structure repo + tooling : layout monorepo (api/worker/widget/ee), uv comme gestionnaire de deps Python.
- DX : hot reload, Makefile/justfile, volumes/réseau Docker.
- Versions Python/Postgres/Redis épinglées au planning.

## Deferred Ideas

- Observabilité Laminar + OpenTelemetry — reportée hors phase 1 (v1).
- CI / gate éval, dual-export Langfuse — v1.
