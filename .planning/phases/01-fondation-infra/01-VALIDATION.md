---
phase: 1
slug: fondation-infra
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-06-09
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio |
| **Config file** | none — Wave 0 installs (pyproject.toml [tool.pytest.ini_options]) |
| **Quick run command** | `uv run pytest -q` |
| **Full suite command** | `uv run pytest --cov` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest -q`
- **After every plan wave:** Run `uv run pytest --cov`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | — | — | DEPLOY-01 | — | docker compose boote tous services | integration | `docker compose up -d && docker compose ps` | ❌ W0 | ⬜ pending |
| TBD | — | — | DEPLOY-02 | — | LiteLLM route clé BYO | integration | `curl -s litellm:4000/health/liveliness` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky · Map à compléter par le planner*

---

## Wave 0 Requirements

- [ ] `tests/conftest.py` — fixtures partagées (app FastAPI, client async)
- [ ] `tests/test_health.py` — stubs pour `/healthz` et `/readyz`
- [ ] pytest + pytest-asyncio + httpx installés via uv

*Planner complète selon les plans réels.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| `docker compose up` cold start complet | DEPLOY-01 | Nécessite Docker daemon + pull images | `docker compose up`, vérifier tous services healthy |

*La plupart des comportements ont une vérification automatisée via pytest + curl.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
