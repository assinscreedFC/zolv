# Cahier des charges, Zolv

> Agent de support client autonome, open source, self hostable, IA native, souverain (GDPR).
> Nom provisoire: **Zolv** (voir section 17, Nom, pour les alternatives). Document de cadrage, version 0.1, 2026-06-07.

---

## Avertissement de lecture

Ce document est le cadrage produit complet du projet. Il couvre **toutes** les fonctionnalités envisagées, y compris celles qui ne seront pas dans la première version. Chaque fonctionnalité est marquée par une phase (`v0`, `v1`, `v2`, `Vision`). Les chiffres marché et les choix techniques sont sourcés en ligne (URL) et l'annexe `docs/RESEARCH-APPENDIX.md` contient les rapports de recherche bruts.

Ce projet est **#3** dans l'exploration en cours. Le **#2** (OS d'agence, Kessel) est cadré séparément comme produit futur qui consommera l'API de Zolv (voir section 8, Intégrations).

---

## 0. Décisions verrouillées (2026-06-07)

Ces décisions priment sur toute mention contraire plus bas dans le document.

- **Nom**: Zolv (vérifier WHOIS + USPTO avant de figer le domaine).
- **Licence**: **AGPL-3.0 + dossier `/ee` propriétaire** (et non Apache). Modèle "Odoo moderne" facon Twenty/Plane/Dub: structure business d'Odoo (community + Enterprise edition + soi comme intégrateur + marketplace futur), mais licence AGPL pour **protéger contre la copie-revente en SaaS**. AGPL bloque qui héberge le code comme service sans rendre ses modifs; LGPL ne protège pas, donc écartée. Sens du changement: démarrer protégé (AGPL), desserrer plus tard si un vrai marketplace émerge (l'inverse est un enfer).
- **Ordre de build**: **Zolv en PREMIER** (avant Kessel). Plus profond, plus proche du revenu, vendable direct via SolidScale.
- **Stratégie marché**: **vertical d'abord puis horizontal**. Vertical de départ = **e-commerce** (cas bornés: statut commande, retours, FAQ; API Shopify documentée; ROI évident; démo facile). Élargissement horizontal après traction.
- **Observabilité**: **Laminar** au départ (infra légère), instrumentation via **OpenTelemetry** (backend interchangeable), **dual-export** possible vers Langfuse plus tard sans perte ni migration.
- **Monétisation**: open-core (AGPL + /ee) + **cloud managé** + **services SolidScale** (Zolv déployé / hébergé / customisé / supporté pour les clients = inbound sans prospection, attaque le mur acquisition d'Anis).
- **v0**: périmètre de la section 10 validé.

---

## 1. Résumé exécutif (la thèse)

Le marché de l'IA support client vaut **15,12 Md$ en 2026** et vise **47,8 Md$ en 2030** (CAGR 25,8 %) ([MarketsandMarkets](https://www.marketsandmarkets.com/Market-Reports/ai-for-customer-service-market-244430169.html)). Le support est le **plus gros segment de l'IA agentique** (32,2 %) ([Evolance](https://evolvancemarketresearch.com/reports/agentic-ai-for-customer-support-automation-market/)).

Tous les leaders (Intercom Fin, Sierra, Decagon, Ada, Zendesk AI) sont **propriétaires, cloud US, et chers** (per resolution 0,99 $ à 2 $, ou 30 k$ a 350 k$+ par an). **Aucun produit open source self hostable ne possede ce créneau.** Le plus proche, Chatwoot, garde son IA (Captain) **payante et propriétaire** ([Chatwoot pricing](https://www.chatwoot.com/pricing/self-hosted-plans/)). Les gros repos OSS (Dify 144k, Langflow 149k) sont des **frameworks**, pas des produits support.

**Zolv comble ce trou**: un agent de support autonome, entierement open source (Apache 2.0, IA comprise), self hostable en une commande, souverain (données qui ne quittent pas votre infra, argument fort en UE), transparent (chaque résolution auditable), sans facturation per resolution. Cible d'entrée: PME et ETI europeennes que les solutions a 30 k$+/an ignorent.

---

## 2. Vision et volonté

**Ce qu'on croit:**

1. **Le support va devenir agentique, mais la confiance manque.** 51 % des organisations rapportent des conséquences négatives dues a l'imprécision de l'IA ([McKinsey 2025](https://neomanex.com/posts/ai-customer-service-statistics)). 46 % des clients disent que le support IA "rarement ou jamais" résout leur probleme ([Groovehq](https://www.groovehq.com/blog/55-ai-customer-support-statistics)). Le gagnant ne sera pas le plus autonome, mais le **plus fiable et le plus auditable**.

2. **Les données client sont souveraines.** Les secteurs régulés (santé, finance) et l'UE post RGPD ne peuvent pas envoyer les conversations clients vers un SaaS hébergé aux US sans friction légale. Le self host n'est pas une option de confort, c'est une exigence pour une part croissante du marché.

3. **L'open source gagne la distribution.** Le pattern open core (cœur OSS gratuit + cloud managé payant) domine la catégorie: n8n (179k stars, 40 M$ ARR), Dify (132k stars), Onyx, OpenHands (60k stars, 18,8 M$ Series A). ([Socket.dev](https://socket.dev/blog/n8n-tops-2025-javascript-rising-stars), [BusinessWire OpenHands](https://www.businesswire.com/news/home/20251118768131/en/OpenHands-Raises-$18.8M-Series-A-to-Bring-Open-Source-Cloud-Coding-Agents-to-Enterprises))

4. **La transparence est un avantage competitif.** Les incumbents gonflent leurs taux de résolution (Ada annonce "jusqu'a 83 %", réel 30 a 50 %; Forethought "jusqu'a 98 %", réel 44 a 87 %; moyenne industrie 44,8 %) ([Groovehq](https://www.groovehq.com/blog/55-ai-customer-support-statistics)). Un outil qui montre la vérité (logs ouverts, éval publique) exploite ce déficit de confiance.

**La volonté:** faire de Zolv **le standard open source de l'agent de support autonome**, comme Twenty l'est devenu pour le CRM. Pas en clonant tout, mais en allant plus profond sur la fiabilité, la souveraineté et la transparence, la ou les géants sont fermés et opaques.

---

## 3. Le problème (marché et douleurs)

### Marché

| Métrique | Chiffre | Source |
|---|---|---|
| Marché IA support 2026 | 15,12 Md$ | [MarketsandMarkets](https://www.marketsandmarkets.com/Market-Reports/ai-for-customer-service-market-244430169.html) |
| Projection 2030 | 47,82 Md$ (CAGR 25,8 %) | idem |
| IA agentique support (part) | 32,2 % du marché agentique | [Evolance](https://evolvancemarketresearch.com/reports/agentic-ai-for-customer-support-automation-market/) |
| Contact centers utilisant de l'IA | 88 % | [USAN 2026](https://www.lorikeetcx.ai/articles/ai-customer-service-statistics) |
| Intégration complete au workflow | seulement 25 % | idem |
| Cout IA vs humain | 0,50 a 0,70 $ vs 6 a 8 $ par interaction | [Teneo/IBM](https://www.lorikeetcx.ai/articles/ai-customer-service-statistics) |

### Douleurs des solutions actuelles (trous a exploiter)

1. **Hallucination / fabrication** (critique). Agents qui inventent des statuts de remboursement, des instructions de livraison. #1 risque cité ([Yuma](https://yuma.ai/blogs/ai-hallucinations-in-customer-service-why-quality-control-architecture-matters)).
2. **Lock-in et non portabilité.** Ada exige Zendesk ou Salesforce pour ses features completes. Bases de connaissance siloées dans des formats propriétaires ([myaskai Ada](https://myaskai.com/blog/ada-ai-agent-complete-guide-2026)).
3. **Pricing opaque.** Seul Fin publie un prix unitaire clair. Sierra, Decagon, Ada, Lorikeet: devis uniquement. Pylon: cout réel 2 a 3x l'annonce ([featurebase Pylon](https://www.featurebase.app/blog/pylon-pricing)).
4. **Désert tarifaire PME.** Plancher des solutions entreprise: 30 a 50 k$/an (Ada, Decagon, Forethought). Sierra demarre a 150 k$+. Rien de crédible et self host pour une équipe de 5 a 50 agents.
5. **Sources de connaissance restreintes.** Ada ne peut pas ingérer PDF, Confluence, Notion, wikis internes, anciens tickets.
6. **Qualité de résolution en boite noire.** Impossible d'auditer pourquoi l'IA a résolu ou escaladé. 95 % des clients attendent de la transparence, 37 % des organisations la fournissent ([Neomanex](https://neomanex.com/posts/ai-customer-service-statistics)).
7. **Résidence des données.** Pas de produit OSS self host, production grade, conforme RGPD natif. Lorikeet existe pour ce besoin mais n'est **pas** self host.

---

## 4. L'opportunité, le slot libre

**Constat sourcé: le créneau "agent de support autonome OSS self host dominant" est OUVERT.** ([Synthese annexe](docs/RESEARCH-APPENDIX.md))

| Projet OSS | Stars (juin 2026) | Licence | Ce que c'est | Vrai agent support autonome ? |
|---|---|---|---|---|
| Dify | ~144k | Apache + restriction SaaS | Builder d'apps LLM | Non, framework |
| Langflow | ~149k | MIT | Builder visuel workflows | Non, framework |
| n8n | ~130k | Sustainable Use (pas OSI) | Automatisation générale | Non |
| RAGFlow | ~82k | Apache 2.0 | Moteur RAG | Non, moteur |
| **Chatwoot** | ~30k | MIT core + **Captain payant** | Helpdesk omnicanal | **Partiel, l'IA est payante** |
| Onyx | ~30k | MIT CE + EE | Assistant connaissance **interne** | Partiel, pas orienté client |
| Botpress | ~14,7k | MIT (SDK) | Builder chatbot cloud first | Non |
| Zammad / FreeScout | ~4k / ~3k | MIT / AGPL | Helpdesk sans IA | Non |

**Le trou précis a posséder:**

> Un produit **entierement open source** (Apache 2.0), self hostable, qui combine: (1) une **inbox support omnicanale** orientée client (widget, email, WhatsApp, Telegram), (2) un **pipeline RAG** sur une base de connaissance auto gérée, (3) une **boucle agent autonome** qui résout les tickets de bout en bout pour les requetes routinieres (cible 50 %+ de déflection), (4) un **handoff humain** contextuel avec historique complet, (5) un **framework d'actions extensible** par les devs, le tout livré en **un seul Docker Compose**, sans feature paywall sur l'IA.

Sous trous qui amplifient l'opportunité:
- **Le trou Chatwoot**: Chatwoot possede le helpdesk (MIT) mais son IA (Captain) est payante. Zolv = "Chatwoot dont l'agent IA serait vraiment open source".
- **Le trou souveraineté UE**: aucun agent support OSS ne se positionne RGPD natif, zéro fuite de données. Angle fort vs Intercom Fin et Zendesk AI (infra cloud US).
- **Le trou prix PME/ETI**: cible exacte (PME et ETI 500 k a 50 M€ CA) que les SaaS entreprise ignorent.

---

## 5. Positionnement et différenciation

**Pitch d'une phrase:** l'agent de support autonome open source et souverain, que vous hébergez chez vous, sans facturation a la résolution ni fuite de données.

| | Eux (proprio: Fin, Sierra, Ada, Decagon) | Eux (OSS: Chatwoot, Onyx, Dify) | **Zolv** |
|---|---|---|---|
| Open source | Non | Partiel (IA payante ou framework) | **Oui, IA comprise (Apache 2.0)** |
| Self host souverain | Non (cloud US) | Helpdesk oui, IA non | **Oui, RGPD natif, zéro egress** |
| Agent autonome livré | Oui | Non (a construire) ou payant | **Oui, prêt a l'emploi** |
| Pricing | Per resolution 0,99 a 2 $ ou 30 k$+/an | Gratuit mais sans IA | **Gratuit self host, cloud optionnel** |
| Transparence (logs, éval) | Boite noire | Variable | **Logs ouverts, éval publique** |
| Cible | Entreprise (gros budgets) | Devs/équipes techniques | **PME/ETI + devs** |

**Les trois axes de différenciation a marteler:**
1. **IA native, pas IA collée.** Boucle agent réelle (LangGraph), pas un chatbot scotché.
2. **Souverain et transparent.** Self host, RGPD natif, chaque décision de l'agent auditable.
3. **Fiable, anti hallucination.** Garde fous multicouches + éval continue comme cœur du produit, pas option.

---

## 6. Pour qui (personas)

**Acheteur A, cœur de cible (et cœur SolidScale): PME/ETI europeenne.**
Responsable support ou dirigeant, 500 k a 50 M€ CA. Veut automatiser le support sans envoyer les données hors UE, sans engager 30 k$/an, sans équipe technique lourde. Douleur: volume de tickets répétitifs, cout humain, exigence RGPD.

**Acheteur B: équipe SaaS B2B ou e-commerce.**
Volume élevé de tickets (statut commande, retours, FAQ produit). Veut le contrôle (self host), l'intégration (Shopify, son back office), et un cout prévisible.

**Acheteur C: dev / growth (la foule qui met les stars).**
Veut un agent **hackable**, self host, BYO clé LLM, extensible (actions custom, MCP). C'est lui qui starre sur GitHub et qui dirige le bouche a oreille. ([Patterns viralité](docs/RESEARCH-APPENDIX.md))

**Utilisateurs internes:**
- **Agent support humain / superviseur**: recoit les escalades avec contexte, corrige, valide. Ses corrections nourrissent l'apprentissage.
- **Admin**: configure la connaissance, les seuils de confiance, les canaux, les actions autorisées.

**Utilisateur final:** le client qui pose une question via le widget, l'email, WhatsApp ou Telegram.

---

## 7. Comment ça s'utilise (flows détaillés)

### 7.1 Mise en route (admin)
1. Déploiement: `docker compose up` (self host) ou compte cloud.
2. Configuration de la clé LLM (BYO key via LiteLLM, OpenAI / Anthropic / Azure / local).
3. **Ingestion de la connaissance**: crawl du site, upload de PDF/DOCX/Markdown (parsing Docling), connecteurs (Notion, Confluence, anciens tickets). Indexation vectorielle automatique.
4. Définition des **seuils de confiance** et des **actions autorisées** (ex: répondre oui, déclencher remboursement non sans validation).
5. Branchement des **canaux** (widget, email, WhatsApp, Telegram, Slack).

### 7.2 Résolution autonome (le cœur)
1. Un message client arrive sur un canal.
2. L'adaptateur de canal le normalise en `Message` commun.
3. **Boucle agent (LangGraph):**
   - classification d'intention,
   - récupération RAG (recherche hybride vecteur + BM25, rerank),
   - rédaction de la réponse contrainte au contexte récupéré,
   - **garde fou** (réponse uniquement depuis le contexte, citation obligatoire, score de confiance, détection PII),
   - **décision**: auto envoi si confiance >= 0,85, sinon escalade humaine.
4. Réponse envoyée, conversation tracée (Langfuse).

### 7.3 Handoff humain contextuel
1. Confiance basse, mot clé sensible (légal, détresse), action a fort impact, ou demande explicite d'un humain: escalade.
2. L'humain recoit la conversation **avec tout l'historique et le brouillon de l'agent** dans l'inbox.
3. L'état du graphe persiste (PostgresSaver), l'escalade survit a un redémarrage et a un délai d'approbation de plusieurs heures.

### 7.4 Apprentissage par correction
1. Chaque correction humaine est un label (`approved` / `modified` / `rejected` + delta).
2. Stockée en Postgres avec la confiance d'origine.
3. Recalibrage périodique des seuils (Expected Calibration Error). Apres 20 a 50 exemples par type d'action, les corrections deviennent few shot ou données de fine tuning.

### 7.5 Pilotage (dashboard)
Taux de résolution, part déflectée, escalades, qualité (faithfulness échantillonnée), trous de connaissance (questions sans bonne réponse), cout par conversation.

---

## 8. Comment ça s'intègre (intégrations)

C'est un produit **API first**: l'agent est un service autonome que n'importe quoi peut brancher.

### Canaux entrants (adaptateurs)
Interface `ChannelAdapter` (`verify_request`, `parse_message`, `send_reply`). L'agent est agnostique du canal.
- **Widget chat** embeddable (script tag + composant React, streaming SSE/WebSocket). `v0`
- **Email** (webhook inbound Mailgun/SendGrid, threading via `In-Reply-To`). `v1`
- **Telegram** (aiogram, async natif, ton terrain). `v1`
- **Slack** (Events API + slack-sdk). `v1`
- **WhatsApp** (Twilio Business API ou Meta Cloud API, gestion de la fenetre 24h). `v1`
- **Voix / téléphonie** (STT/TTS). `v2`

### API et extensibilité
- **API REST publique** (OpenAPI), clés virtuelles par service (via LiteLLM). `v1`
- **SDK** Python et JS. `v2`
- **Webhooks sortants** (événements: `conversation.created`, `resolved`, `escalated`, `action.requested`). `v1`
- **MCP natif** (Model Context Protocol): exposer l'agent comme outil, et consommer des outils externes. `v2`
- **Framework d'actions** (function registry): le dev déclare des outils (statut commande, remboursement, changement de compte) que l'agent peut appeler. `v2`

### Intégration helpdesk existant
- Import de base de connaissance et d'anciens tickets (Zendesk, Chatwoot). `v1`
- Handoff vers un helpdesk existant plutot que l'inbox interne. `v2`

### Branchement du futur OS d'agence (#2)
L'OS d'agence consommera l'**API publique de Zolv** comme cerveau IA: le support client de l'agence (et plus tard d'autres fonctions agent: relance, qualification) tournera sur Zolv. Zolv reste **autonome et découplé**, l'OS d'agence n'est qu'un consommateur parmi d'autres. C'est la raison de construire Zolv en standalone API first et pas en module.

---

## 9. Architecture technique

Stack recommandé pour un dev solo Python/FastAPI + React + Postgres. Tout sourcé (détails et alternatives en annexe `docs/RESEARCH-APPENDIX.md`).

| Couche | Choix | Pourquoi | Source |
|---|---|---|---|
| Orchestration agent | **LangGraph** | Graphe cyclique, `interrupt_before` (HITL natif), checkpoint Postgres, multi provider | [Speakeasy](https://www.speakeasy.com/blog/ai-agent-framework-comparison) |
| RAG, vector store | **pgvector** (HNSW) + hybride BM25 | Zéro infra nouvelle, suffisant jusqu'a 10M vecteurs, 11ms p50 | [Markaicode](https://markaicode.com/vs/qdrant-vs-pgvector/) |
| RAG, chunking | Recursive 400 a 512 tokens, overlap 10 a 20 % | Meilleur défaut | [Firecrawl](https://www.firecrawl.dev/blog/best-chunking-strategies-rag) |
| RAG, embeddings | `text-embedding-3-small` ou `bge-m3` (self host, multilingue) | bge-m3 = atout FR/UE | [kapa.ai](https://www.kapa.ai/blog/how-to-build-a-rag-pipeline-from-scratch-in-2026) |
| RAG, rerank | cross-encoder `ms-marco-MiniLM-L-6-v2` | +15 a 25 % qualité | [Blockchain Council](https://www.blockchain-council.org/ai/production-ready-rag-pipeline-vector-databases-chunking-embeddings-retrieval-tuning/) |
| Éval offline | **RAGAS + DeepEval** (gate CI) | Métriques RAG sans labels, blocage de merge sur régression | [Dextralabs](https://dextralabs.com/blog/production-rag-in-2025-evaluation-cicd-observability/) |
| Garde fous | **NeMo Guardrails** | Regles déclaratives, citation, anti PII | [SwiftFlutter](https://swiftflutter.com/reducing-ai-hallucinations-12-guardrails-that-cut-risk-immediately) |
| LLM as judge | Claude Haiku / GPT-4o-mini (échantillon runtime) | Vérif faithfulness a bas cout | [Datavlab](https://datavlab.ai/post/rag-evaluation-methods-metrics-2026-guide) |
| Observabilité | **Langfuse** self host (ou Laminar, plus léger) | MIT, intégration LangGraph, scores Postgres | [Laminar](https://laminar.sh/article/langfuse-alternatives-2026) |
| Workers / queue | **Arq** + Redis | Async natif, 50 appels LLM concurrents en 80 Mo vs 2,5 Go pour Celery | [Dquan](https://dangquan1402.github.io/llm-engineering-notes/2026/04/02/lightweight-task-queues-for-llm-apps.html) |
| Routing LLM / BYO key | **LiteLLM Proxy** | API compatible OpenAI, 100+ providers, fallback, cout | [LiteLLM](https://github.com/BerriAI/litellm/) |
| Packaging | Docker Compose (6 a 8 services) | api + worker + postgres + redis + litellm + langfuse | [LiteLLM deploy](https://docs.litellm.ai/docs/proxy/deploy) |
| Frontend | React (widget + dashboard) + Vercel AI SDK pour le streaming | Cohérent avec tes compétences | — |

**Schéma de la boucle (texte):**
```
message (canal) -> ChannelAdapter.parse -> [LangGraph]
   classify -> retrieve (pgvector hybride + rerank) -> draft
   -> guardrail (NeMo + confidence + citation) -> judge (échantillon)
   -> decision: auto-send (>=0.85) | human handoff (<0.85)
   -> ChannelAdapter.send_reply  | inbox humaine (PostgresSaver)
trace -> Langfuse ; correction humaine -> Postgres -> recalibrage
```

**Éval comme cœur (la viande technique, ce qui n'est pas un wrapper):**
trois couches obligatoires: golden dataset offline (RAGAS), gate CI/CD (DeepEval bloque le merge sur régression), garde fous runtime + échantillonnage faithfulness en production. C'est ce qui réduit l'hallucination de 71 a 89 % ([SwiftFlutter](https://swiftflutter.com/reducing-ai-hallucinations-12-guardrails-that-cut-risk-immediately)) et ce que les incumbents ne montrent pas.

---

## 10. Liste exhaustive des fonctionnalités, par phase

> Tout est listé, meme ce qui n'est pas dans la v0. La phase indique quand.

### Phase v0, MVP (4 a 8 semaines)
- Ingestion: crawl site, upload PDF/DOCX/MD (Docling)
- Pipeline RAG: pgvector, chunking, embeddings, recherche hybride, rerank
- Boucle agent LangGraph (classify, retrieve, draft, guardrail, respond/escalate)
- Garde fous de base (RAG only, citation obligatoire, score de confiance)
- Canal 1: widget chat embeddable + API `/chat`
- Handoff humain basique (escalade vers inbox) avec historique
- Dashboard minimal (conversations, taux de résolution, escalades)
- Self host Docker Compose + LiteLLM BYO key
- Éval offline RAGAS + golden dataset

### Phase v1, production ready
- Canaux: email, Telegram, Slack, WhatsApp
- Inbox humaine complete (assignation, statuts, SLA)
- Boucle d'apprentissage (corrections -> recalibrage des seuils)
- Observabilité Langfuse + traces + alertes de dérive
- Gate CI d'éval (DeepEval), LLM as judge en échantillon runtime
- Multi LLM routing + fallback
- Connecteurs connaissance (Notion, Confluence, Google Drive, import Zendesk/Chatwoot)
- Multilingue (bge-m3), atout marché FR/UE
- Roles et permissions basiques
- API REST publique + clés virtuelles, webhooks sortants

### Phase v2, plateforme et scale
- Framework d'actions / tool calling (statut commande, remboursement, changement compte) via function registry
- MCP natif (exposer et consommer des outils)
- Multi tenant (pour le cloud managé)
- SSO / RBAC (édition entreprise)
- Analytics avancés, rapports exportables
- Marketplace de connecteurs et d'actions
- A/B testing de prompts
- Canal voix / téléphonie (STT/TTS)
- Fine tuning / few shot auto depuis les corrections
- SDK Python et JS
- Conformité: journaux d'audit, résidence des données, EU AI Act Article 14 (oversight humain, exigible 2026-08-02), export/suppression RGPD

### Phase Vision (long terme)
- Plateforme multi verticale: le meme cœur agent sert d'autres fonctions (SDR/relance, ops/back office, knowledge interne)
- L'agent core devient le cerveau que l'OS d'agence (#2) branche
- Coordination multi agents (équipe d'agents)
- Auto amélioration continue pilotée par l'éval

---

## 11. Modele économique

Open core, pattern dominant et prouvé de la catégorie (Onyx, n8n, Dify, OpenHands).

- **Cœur OSS gratuit** (Apache 2.0, IA comprise), self host. Moteur d'adoption et de stars.
- **Cloud managé** (hébergement, scaling, mises a jour, base vectorielle gérée). Abonnement mensuel, cible PME qui ne veulent pas gérer l'infra. C'est ~55 % du revenu chez n8n ([Sacra n8n](https://sacra.com/c/n8n/)).
- **Édition entreprise** (SSO, RBAC, analytics avancés, connecteurs premium, support SLA). Modele Onyx/Chatwoot.
- **Pas de facturation per resolution** sur le self host: c'est le différenciateur anti Intercom, anti lock in.

Benchmarks de conversion open core: 2 a 5 % freemium vers payant en moyenne, 35 % des clients entreprise 100k$+ démarrent sur le tier gratuit (Confluent) ([Monetizely](https://www.getmonetizely.com/articles/monetizing-open-source-software-pricing-strategies-for-open-core-saas)).

**Garde fou cout (Gartner, jan 2026):** d'ici 2030, le cout GenAI par résolution pourrait dépasser 3 $, au dessus de certains agents humains offshore ([Gartner](https://www.gartner.com/en/newsroom/press-releases/2026-01-26-gartner-predicts-genai-cost-per-resolution-for-customer-service-will-exceed-offshore-human-agent-costs-by-2030)). Conséquence design: optimiser le cout par résolution (rerank, cache, petits modeles sur les taches simples, BYO key) est un avantage produit, pas un détail.

---

## 12. Licence

**AGPL-3.0 sur le cœur + dossier `/ee` propriétaire** (décision verrouillée, voir section 0).

Le cœur agent reste **entierement OSS** (AGPL est une licence OSI), donc on garde le halo "même l'IA est ouverte" (anti Chatwoot dont l'IA est payante), **et** on protège contre la copie-revente en SaaS (clause réseau AGPL). Les features entreprise (SSO, RBAC, multi-tenant a l'échelle, analytics avancés) vivent dans `/ee` sous licence propriétaire. Revenu: cloud managé + services SolidScale + connecteurs premium, pas le verrouillage de la boucle agent.

Pourquoi pas Apache (recommandation initiale): Apache donne zéro protection contre un concurrent financé qui forke, améliore en secret et revend en SaaS fermé. Pour un projet solo et nouveau, AGPL protège mieux. On peut desserrer vers plus permissif plus tard (facile); l'inverse est un enfer.

Trademark le nom "Zolv": ils peuvent forker le code, pas l'appeler Zolv.

---

## 13. Go-to-market et stratégie de stars

Ce qui rend un repo agent viral en 2025-2026, d'apres les cas réels (OpenClaw 210k stars en jours, Paperclip 30k en 3 semaines, n8n +112k en 2025) ([annexe](docs/RESEARCH-APPENDIX.md)):

1. **Un concept résonnant**, pas juste une feature. Le modele mental est le hook ("l'agent de support souverain que tu héberges").
2. **Une démo qui marche en 30 secondes**, dans le README ou une courte vidéo (un client pose une question, l'agent résout, citation visible).
3. **Architecture hackable**: registre d'outils propre, la communauté ajoute des intégrations en jours.
4. **Self host / BYO key / local first**: un `docker compose up`, pas de login cloud obligatoire au jour 1.
5. **Timing sur la vague agentique**.
6. **Lancer OSS + option cloud des le jour 1**, ne pas attendre que le cœur soit "stable".

Premiers canaux: Hacker News (Show HN), r/selfhosted, r/opensource, X. Cible initiale de validation: obtenir 20 a 50 déploiements réels (dont SolidScale en dogfooding) avant de courir apres les stars.

---

## 14. Directions alternatives possibles

Le projet pourrait prendre d'autres angles. Documentés pour décision (analyse sourcée complete en annexe).

| Direction | Incumbent | Concurrence OSS | Potentiel stars | Monétisation | Difficulté solo | Verdict |
|---|---|---|---|---|---|---|
| **A. Support autonome (retenu)** | Fin, Sierra, Decagon | Aucune dominante | Moyen a fort | Cloud + EE | Moyen | **Retenu, slot libre, souveraineté, fit SolidScale** |
| B. Support vertical e-commerce | Gorgias, Zendesk | Aucune niche | Moyen a fort | Per ticket 0,50 a 0,90 $ | Moyen | Fort revenu, plus étroit. Option de wedge dans A. |
| C. Knowledge interne / RAG (clone Glean) | Glean (7,2 Md$, 300 M$ ARR) | Onyx 17k, RAGFlow 62k | **Fort** | Open core 20 $/user | Moyen | Fort en stars mais Onyx/RAGFlow déja la, différenciation dure |
| D. SDR / outbound autonome | 11x, Artisan, Clay | Quasi nulle | Faible | Per meeting | **Tres haute** | Eviter, data lourd, exposition légale, crise de crédibilité (scandale 11x) |
| E. Ops / back office (clone Zapier+IA) | Zapier, Lindy | n8n 177k | Fort plafond | Fair code cloud | Haute (connecteurs) | Eviter horizontal, n8n trop dominant |
| F. Qualification de leads inbound | Drift, Qualified | Chatwoot | Moyen | Per lead | Moyen bas | Trop étroit en standalone, bon module dans A ou #2 |
| G. Framework agent (vs produit) | Dify, Lindy | Dify 131k, CrewAI 52k | Tres fort | Open core, stars ≠ revenu | Haute | Demande des années d'écosysteme, pas solo |

**Variantes de positionnement de A:**
- **Horizontal** (tout secteur) vs **vertical e-commerce** (B): le vertical donne plus de traction utilisateur et un ROI mesurable (per ticket), l'horizontal plus de stars. L'IA verticale délivre 2,3x plus de ROI ([actgsys](https://actgsys.com/en/blog/vertical-ai-agents-industry-specific-2026)). Option recommandée: **horizontal au cœur, premier connecteur vertical e-commerce (Shopify) en v1** pour la démo ROI.
- **Souveraineté UE d'abord** (cible FR/SolidScale) vs **global**: le cœur OSS est global (stars), le cloud managé peut démarrer UE/RGPD (revenu + fit SolidScale).

---

## 15. Ma recommandation

**Construire A (support autonome) en standalone, API first, Apache 2.0, avec ces partis pris:**
1. **Cœur horizontal**, premier **connecteur vertical e-commerce (Shopify)** en v1 pour une démo ROI chiffrable.
2. **Souveraineté et transparence** comme axe marketing n°1 (différencie de tous les incumbents US, colle au marché FR/UE et a SolidScale).
3. **L'éval et les garde fous au cœur** (pas option): c'est la viande technique qui fait la fierté et le respect dev, et qui répond au déficit de confiance du marché.
4. **OSS + cloud des le jour 1**, README avec démo de 30 secondes.
5. **SolidScale comme premier utilisateur réel** (dogfooding = crédibilité + premier cas).

Pourquoi A plutot que C (knowledge interne, plus de stars potentiels): C est plus encombré (Onyx, RAGFlow déja a 17k et 62k), et A est **plus proche du revenu**, **plus aligné SolidScale** (c'est ce que tu vends), et le slot y est **plus libre**. C reste le plan B si l'objectif bascule "stars avant revenu".

---

## 16. Risques et mitigations

| Risque | Gravité | Mitigation |
|---|---|---|
| Hallucination casse la confiance | Critique | Éval + garde fous au cœur, citation obligatoire, seuils de confiance, handoff par défaut en cas de doute |
| Cout LLM par résolution qui dérape | Haute | BYO key, rerank, cache, petits modeles sur taches simples, mesure du cout par conv des la v0 |
| La catégorie bouge vite (un concurrent OSS sort) | Haute | Vitesse d'exécution, README/démo, souveraineté comme moat défendable |
| Sprawl (trop de canaux/features) | Moyenne | Phases strictes, v0 = 1 canal, refuser le scope creep |
| Chatwoot rend Captain gratuit | Moyenne | Avance produit + positionnement IA 100 % OSS + souveraineté + UX |
| Conformité (EU AI Act, RGPD) sous estimée | Moyenne | HITL natif (déja dans l'archi), journaux d'audit en v2, export/suppression |
| Solo dev, bande passante | Haute | Phases courtes, MVP étroit, dogfooding qui force le focus |

---

## 17. Nom

`Zolv` est **provisoire**. Recherche de disponibilité (best effort, annexe):

- **Conflits confirmés, a éviter**: Resolvd (société active resolvd.ai), Frontline (getfrontline.ai actif + proximité Microsoft/Zebra), Servio (plusieurs sociétés), Maon (deux sociétés).
- **Faible conflit mais fade**: Helpward.
- **Frais, probablement disponibles** (a vérifier par registrar + USPTO avant de figer): **Zolv**, **Tolin**, **Dreso**.

Décision a prendre par Anis. Recommandation provisoire: **Zolv** (court, évoque "resolve", peu de bruit). Le renommage est trivial a ce stade (un dossier + un titre).

---

## 18. Décisions ouvertes (a trancher par Anis)

1. **Nom définitif** (Zolv / Tolin / Dreso / autre).
2. **Horizontal d'abord vs vertical e-commerce d'abord** (reco: horizontal + connecteur Shopify v1).
3. **Souveraineté UE comme axe n°1** oui/non (reco: oui).
4. **Périmetre exact de la v0** (valider la liste section 10, phase v0).
5. **Observabilité**: Langfuse (complet) vs Laminar (plus léger). Reco: Laminar pour démarrer, moins de services.
6. **Objectif dominant**: revenu (reco A) ou stars (alors envisager C en complément).

---

## 19. Sources principales

Marché et incumbents: [MarketsandMarkets](https://www.marketsandmarkets.com/Market-Reports/ai-for-customer-service-market-244430169.html), [Evolance](https://evolvancemarketresearch.com/reports/agentic-ai-for-customer-support-automation-market/), [Gartner cout/résolution](https://www.gartner.com/en/newsroom/press-releases/2026-01-26-gartner-predicts-genai-cost-per-resolution-for-customer-service-will-exceed-offshore-human-agent-costs-by-2030), [Groovehq stats](https://www.groovehq.com/blog/55-ai-customer-support-statistics), [Neomanex](https://neomanex.com/posts/ai-customer-service-statistics), [Lorikeet stats](https://www.lorikeetcx.ai/articles/ai-customer-service-statistics).

Slot OSS et licences: [Chatwoot pricing](https://www.chatwoot.com/pricing/self-hosted-plans/), [Onyx GitHub](https://github.com/onyx-dot-app/onyx), [Dify GitHub](https://github.com/langgenius/dify), [Jimmy Song comparaison OSS](https://jimmysong.io/blog/open-source-ai-agent-workflow-comparison/), [Fini, zéro OSS](https://www.usefini.com/guides/alternatives-to-ai-customer-support-tools).

Architecture: [Speakeasy frameworks](https://www.speakeasy.com/blog/ai-agent-framework-comparison), [Firecrawl chunking](https://www.firecrawl.dev/blog/best-chunking-strategies-rag), [Markaicode pgvector](https://markaicode.com/vs/qdrant-vs-pgvector/), [Dextralabs éval](https://dextralabs.com/blog/production-rag-in-2025-evaluation-cicd-observability/), [SwiftFlutter garde fous](https://swiftflutter.com/reducing-ai-hallucinations-12-guardrails-that-cut-risk-immediately), [Laminar observabilité](https://laminar.sh/article/langfuse-alternatives-2026), [Arq vs Celery](https://dangquan1402.github.io/llm-engineering-notes/2026/04/02/lightweight-task-queues-for-llm-apps.html), [LiteLLM](https://github.com/BerriAI/litellm/).

Stratégie, viralité, monétisation, noms: [Socket.dev n8n](https://socket.dev/blog/n8n-tops-2025-javascript-rising-stars), [OSSInsight zero-human](https://ossinsight.io/blog/zero-human-company-2026), [OpenClaw analyse](https://medium.com/@Micheal-Lanham/210-000-github-stars-in-10-days-what-openclaws-architecture-teaches-us-about-building-personal-ai-dae040fab58f), [actgsys vertical AI](https://actgsys.com/en/blog/vertical-ai-agents-industry-specific-2026), [Monetizely open core](https://www.getmonetizely.com/articles/monetizing-open-source-software-pricing-strategies-for-open-core-saas), [NocoBase top OSS agents](https://medium.com/@nocobase/top-18-open-source-ai-agent-projects-with-the-most-github-stars-f58c11c2bf6c).

> Liste exhaustive des sources et rapports de recherche bruts: `docs/RESEARCH-APPENDIX.md`.
