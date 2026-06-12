# Requirements: Zolv

**Defined:** 2026-06-09
**Core Value:** L'agent résout les tickets de façon fiable et auditable (anti-hallucination, citation, éval au cœur) — la confiance prime sur l'autonomie maximale.

## v1 Requirements

> Périmètre du milestone courant = **v0 MVP** (section 10 du cahier des charges). Objectif : agent qui résout vraiment, dogfooding SolidScale.

### Ingestion

- [ ] **INGEST-01**: Admin peut crawler une URL de site pour ingérer ses pages dans la base de connaissance
- [ ] **INGEST-02**: Admin peut uploader des fichiers PDF/DOCX/Markdown (parsés via Docling) dans la base de connaissance
- [ ] **INGEST-03**: Les documents ingérés sont automatiquement chunkés et indexés vectoriellement

### RAG

- [x] **RAG-01**: Le système récupère le contexte pertinent via recherche hybride (pgvector HNSW + BM25)
- [x] **RAG-02**: Les candidats récupérés sont rerankés par cross-encoder avant rédaction
- [x] **RAG-03**: La recherche retourne les passages sources avec leur référence (pour citation)

### Agent

- [x] **AGENT-01**: L'agent classifie l'intention du message entrant
- [x] **AGENT-02**: L'agent rédige une réponse contrainte au contexte récupéré (boucle LangGraph classify→retrieve→draft→guardrail→decide)
- [x] **AGENT-03**: L'agent auto-envoie si confiance ≥ 0,85, sinon escalade
- [x] **AGENT-04**: L'état du graphe persiste en Postgres (l'escalade survit à un redémarrage)

### Garde-fous

- [x] **GUARD-01**: L'agent répond uniquement depuis le contexte récupéré (pas de génération libre)
- [x] **GUARD-02**: Chaque réponse inclut une citation vers sa source
- [x] **GUARD-03**: Chaque réponse porte un score de confiance

### Canal Widget

- [x] **CHAN-01**: Le client final peut poser une question via un widget chat embeddable
- [x] **CHAN-02**: Le widget streame la réponse de l'agent (SSE/WebSocket)
- [x] **CHAN-03**: Endpoint API public `/chat` accepte un message et renvoie une réponse

### Handoff humain

- [x] **HAND-01**: Les conversations à faible confiance ou sensibles escaladent vers une inbox humaine
- [x] **HAND-02**: L'humain reçoit l'historique complet + le brouillon de l'agent à l'escalade

### Dashboard

- [x] **DASH-01**: Admin peut voir la liste des conversations
- [x] **DASH-02**: Admin peut voir le taux de résolution et le nombre d'escalades

### Déploiement

- [ ] **DEPLOY-01**: La stack complète tourne via un seul `docker compose up`
- [ ] **DEPLOY-02**: La clé LLM est configurable (BYO key via LiteLLM)

### Éval

- [x] **EVAL-01**: Une éval offline RAGAS tourne contre un golden dataset

## v2 Requirements

> Reporté. Phases v1 (production-ready) et v2 (plateforme) du cahier.

### Canaux (v1)

- **CHAN-04**: Canal email (webhook inbound, threading In-Reply-To)
- **CHAN-05**: Canal Telegram (aiogram)
- **CHAN-06**: Canal Slack (Events API)
- **CHAN-07**: Canal WhatsApp (Twilio/Meta Cloud API)

### Apprentissage & Observabilité (v1)

- **LEARN-01**: Corrections humaines stockées comme labels (approved/modified/rejected)
- **LEARN-02**: Recalibrage périodique des seuils de confiance
- **OBS-01**: Observabilité Langfuse + traces + alertes de dérive
- **OBS-02**: Gate CI d'éval DeepEval (blocage merge sur régression)
- **OBS-03**: LLM-as-judge en échantillon runtime (faithfulness)

### Connaissance & Plateforme (v1/v2)

- **INGEST-04**: Connecteurs Notion/Confluence/Google Drive + import Zendesk/Chatwoot
- **RAG-04**: Multilingue (bge-m3)
- **API-01**: API REST publique + clés virtuelles + webhooks sortants
- **ACTION-01**: Framework d'actions / tool-calling (statut commande, remboursement) — v2
- **MCP-01**: MCP natif (exposer et consommer des outils) — v2
- **SHOP-01**: Connecteur Shopify (démo ROI vertical e-commerce) — v1

## Out of Scope

Explicitement exclu de **ce milestone v0**.

| Feature | Reason |
|---------|--------|
| Tout canal hors widget (email, Telegram, Slack, WhatsApp) | v0 = 1 seul canal, anti scope creep |
| Connecteur Shopify / vertical e-commerce | v1 — démo ROI après que le cœur marche |
| Boucle d'apprentissage / recalibrage seuils | v1 — nécessite volume de corrections |
| Langfuse, gate CI DeepEval, LLM-as-judge runtime | v1 — Laminar + RAGAS offline suffisent au MVP |
| Multi-tenant, SSO/RBAC, analytics avancés | v2 — édition entreprise |
| Voix/téléphonie, marketplace, fine-tuning, SDK | v2 |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| DEPLOY-01 | Phase 1 — Fondation infra | Complete |
| DEPLOY-02 | Phase 1 — Fondation infra | Complete |
| INGEST-01 | Phase 2 — Ingestion connaissance | Complete |
| INGEST-02 | Phase 2 — Ingestion connaissance | Complete |
| INGEST-03 | Phase 2 — Ingestion connaissance | Complete |
| RAG-01 | Phase 3 — Pipeline RAG | Complete |
| RAG-02 | Phase 3 — Pipeline RAG | Complete |
| RAG-03 | Phase 3 — Pipeline RAG | Complete |
| AGENT-01 | Phase 4 — Boucle agent + garde-fous | Complete |
| AGENT-02 | Phase 4 — Boucle agent + garde-fous | Complete |
| AGENT-03 | Phase 4 — Boucle agent + garde-fous | Complete |
| AGENT-04 | Phase 4 — Boucle agent + garde-fous | Complete |
| GUARD-01 | Phase 4 — Boucle agent + garde-fous | Complete |
| GUARD-02 | Phase 4 — Boucle agent + garde-fous | Complete |
| GUARD-03 | Phase 4 — Boucle agent + garde-fous | Complete |
| CHAN-01 | Phase 5 — Canal widget + handoff | Complete |
| CHAN-02 | Phase 5 — Canal widget + handoff | Complete |
| CHAN-03 | Phase 5 — Canal widget + handoff | Complete |
| HAND-01 | Phase 5 — Canal widget + handoff | Complete |
| HAND-02 | Phase 5 — Canal widget + handoff | Complete |
| DASH-01 | Phase 6 — Dashboard + éval | Complete |
| DASH-02 | Phase 6 — Dashboard + éval | Complete |
| EVAL-01 | Phase 6 — Dashboard + éval | Complete |

**Coverage:**
- v0 requirements: 22 total
- Mapped to phases: 22 ✓
- Unmapped: 0 ✓

---
*Requirements defined: 2026-06-09*
*Last updated: 2026-06-09 — traceability complète, roadmap v0 créé*
