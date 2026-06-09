# Zolv

## What This Is

Zolv est un agent de support client **autonome, open source, self-hostable et souverain (RGPD)**. Il résout de bout en bout les tickets routiniers (statut commande, retours, FAQ) à partir d'une base de connaissance auto-gérée, escalade vers un humain en cas de doute, et trace chaque décision. Cible : PME/ETI européennes et devs que les solutions propriétaires US à 30 k$+/an ignorent. IA comprise dans l'open source (anti-Chatwoot dont l'IA est payante).

## Core Value

L'agent doit **résoudre les tickets de façon fiable et auditable** — la confiance (anti-hallucination, citation obligatoire, éval au cœur) prime sur l'autonomie maximale. Si tout le reste échoue, ceci doit marcher : une question client → une réponse correcte, sourcée, ou une escalade propre.

## Requirements

### Validated

(Aucun encore — greenfield, ship to validate)

### Active

<!-- Périmètre du milestone courant = v0 MVP (section 10 du cahier des charges). -->

- [ ] Ingestion connaissance : crawl site + upload PDF/DOCX/MD (Docling)
- [ ] Pipeline RAG : pgvector HNSW, chunking, embeddings, recherche hybride vecteur+BM25, rerank
- [ ] Boucle agent LangGraph : classify → retrieve → draft → guardrail → respond/escalate
- [ ] Garde-fous de base : réponse RAG-only, citation obligatoire, score de confiance
- [ ] Canal widget chat embeddable + API `/chat` (streaming SSE/WebSocket)
- [ ] Handoff humain basique : escalade vers inbox avec historique complet + brouillon agent
- [ ] Dashboard minimal : conversations, taux de résolution, escalades
- [ ] Self-host Docker Compose + LiteLLM BYO key
- [ ] Éval offline RAGAS + golden dataset

### Out of Scope

<!-- Reporté hors de ce milestone v0. Reasoning pour éviter le re-scope. -->

- Canaux email / Telegram / Slack / WhatsApp — v1 (v0 = 1 seul canal, anti scope creep)
- Connecteur Shopify / vertical e-commerce — v1 (démo ROI après que le cœur marche)
- Boucle d'apprentissage par correction / recalibrage seuils — v1
- Observabilité Langfuse + gate CI DeepEval + LLM-as-judge runtime — v1
- Multi-LLM routing/fallback, multilingue bge-m3, rôles/permissions — v1
- Framework d'actions / tool-calling, MCP, multi-tenant, SSO/RBAC — v2
- Voix/téléphonie, marketplace, fine-tuning, SDK — v2

## Context

- **Greenfield** : aucun code, uniquement le cadrage (`CAHIER-DES-CHARGES.md`, `docs/RESEARCH-APPENDIX.md`). Tout est sourcé en ligne.
- Dev solo Python/FastAPI + React + Postgres. Stack et alternatives détaillées en annexe recherche.
- Marché IA support : 15,12 Md$ en 2026 → 47,8 Md$ en 2030 (CAGR 25,8 %). Slot "agent support autonome OSS self-host dominant" OUVERT.
- **SolidScale** = premier utilisateur réel (dogfooding) → crédibilité + 1er cas. Objectif milestone : revenu/dogfooding avant les stars.
- Projet #3 dans l'exploration ; #2 (OS d'agence Kessel) consommera l'API publique de Zolv plus tard → Zolv doit être **standalone, API-first, découplé**.

## Constraints

- **Tech stack**: FastAPI + LangGraph + pgvector + RAGAS/DeepEval + NeMo Guardrails + Laminar/OTel + Arq+Redis + LiteLLM + React — verrouillé (section 0 cahier).
- **Licence**: AGPL-3.0 sur le cœur + dossier `/ee` propriétaire — protège contre copie-revente SaaS, garde le halo "IA ouverte".
- **Architecture**: API-first, agnostique du canal (`ChannelAdapter`), état du graphe persisté Postgres (HITL survit aux redémarrages).
- **Souveraineté**: données ne quittent pas l'infra, RGPD natif, zéro egress — axe marketing n°1.
- **Packaging**: un seul `docker compose up`, BYO clé LLM, pas de login cloud obligatoire jour 1.
- **Coût/résolution**: optimisé dès v0 (rerank, cache, petits modèles sur tâches simples) — avantage produit, pas détail.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Nom = Zolv (provisoire) | Court, évoque "resolve", peu de conflit. Vérifier WHOIS+USPTO avant de figer | — Pending |
| Licence AGPL + /ee (pas Apache) | AGPL bloque la copie-revente SaaS ; desserrer plus tard est facile, l'inverse non | — Pending |
| Zolv en premier (avant Kessel) | Plus profond, plus proche du revenu, vendable via SolidScale | — Pending |
| Vertical e-commerce après cœur | Cas bornés + ROI évident, mais v0 = cœur horizontal d'abord | — Pending |
| Laminar + OpenTelemetry au départ | Infra légère, backend interchangeable, dual-export Langfuse plus tard sans migration | — Pending |
| Observabilité Laminar (pas Langfuse v0) | Moins de services à self-host pour le MVP | — Pending |
| Objectif milestone = revenu/dogfooding | SolidScale 1er user réel ; produit qui marche avant les stars | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-06-09 after initialization*
