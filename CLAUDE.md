<!-- GSD:project-start source:PROJECT.md -->
## Project

**Zolv**

Zolv est un agent de support client **autonome, open source, self-hostable et souverain (RGPD)**. Il résout de bout en bout les tickets routiniers (statut commande, retours, FAQ) à partir d'une base de connaissance auto-gérée, escalade vers un humain en cas de doute, et trace chaque décision. Cible : PME/ETI européennes et devs que les solutions propriétaires US à 30 k$+/an ignorent. IA comprise dans l'open source (anti-Chatwoot dont l'IA est payante).

**Core Value:** L'agent doit **résoudre les tickets de façon fiable et auditable** — la confiance (anti-hallucination, citation obligatoire, éval au cœur) prime sur l'autonomie maximale. Si tout le reste échoue, ceci doit marcher : une question client → une réponse correcte, sourcée, ou une escalade propre.

### Constraints

- **Tech stack**: FastAPI + LangGraph + pgvector + RAGAS/DeepEval + NeMo Guardrails + Laminar/OTel + Arq+Redis + LiteLLM + React — verrouillé (section 0 cahier).
- **Licence**: AGPL-3.0 sur le cœur + dossier `/ee` propriétaire — protège contre copie-revente SaaS, garde le halo "IA ouverte".
- **Architecture**: API-first, agnostique du canal (`ChannelAdapter`), état du graphe persisté Postgres (HITL survit aux redémarrages).
- **Souveraineté**: données ne quittent pas l'infra, RGPD natif, zéro egress — axe marketing n°1.
- **Packaging**: un seul `docker compose up`, BYO clé LLM, pas de login cloud obligatoire jour 1.
- **Coût/résolution**: optimisé dès v0 (rerank, cache, petits modèles sur tâches simples) — avantage produit, pas détail.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:STACK.md -->
## Technology Stack

Technology stack not yet documented. Will populate after codebase mapping or first phase.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, or `.github/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
