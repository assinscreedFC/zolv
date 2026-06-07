# Annexe de recherche, Zolv

> Rapports de recherche bruts produits par 5 agents de recherche paralleles, 2026-06-07. Toutes les affirmations sont sourcées. Sert de base factuelle au `CAHIER-DES-CHARGES.md`.

---

## Rapport 1, Marché et incumbents (agent autonome support)

### Joueurs propriétaires (synthese)

| Acteur | Autonomie | Pricing | Note | Source |
|---|---|---|---|---|
| Intercom Fin | Résolution autonome bout en bout | **0,99 $ / résolution** | Le seul prix unitaire clair du marché. Fin 3.0 annonce 78 % | [minami.ai](https://minami.ai/blog/intercom-fin-ai-agent-pricing) |
| Sierra (Bret Taylor) | Agentique, actions back end | Outcome based, ~150 a 350 k$+/an | 200 M$ ARR, 15,8 Md$ valo (mai 2026) | [TechCrunch](https://techcrunch.com/2026/05/04/sierra-raises-950m-as-the-race-to-own-enterprise-ai-gets-serious/) |
| Decagon | Autonome, intégrations internes | Per conversation ou per résolution, 50k$+ | 4,5 Md$ valo (Series D, jan 2026) | [CMSwire](https://www.cmswire.com/contact-center/decagon-triples-valuation-to-45b-with-250m-series-d/) |
| Lorikeet | Autonome, secteurs régulés | Custom usage | Spécialiste fintech/health, pas self host | [Lorikeet](https://www.lorikeetcx.ai/articles/ai-customer-service-statistics) |
| Gorgias AI | Autonome e-commerce | 0,90 a 1,00 $ / interaction | Shopify natif, double facturation possible | [eesel](https://www.eesel.ai/blog/how-much-does-gorgias-ai-really-cost) |
| Zendesk AI | Autonome standard + voix | Suite 55 a 169 $/agent + outcome 1,50 a 2 $ | A acquis Forethought (mars 2026) | [CMSwire Relate 2026](https://www.cmswire.com/customer-experience/zendesk-unveils-autonomous-ai-workforce-at-relate-2026/) |
| Ada | Autonome, "jusqu'a 83 %" (réel 30 a 50 %) | Per conversation, plancher ~30k$/an | Ne lit pas PDF/Notion/Confluence | [myaskai](https://myaskai.com/blog/ada-ai-agent-complete-guide-2026) |
| Forethought | Déflection 44 a 87 % (annonce 98 %) | Plateforme + ~0,12 $/déflection | Filiale Zendesk | [chatarmin](https://chatarmin.com/en/blog/forethought-pricing) |
| Chatbase | FAQ + actions limitées | 40 a 400 $/mois + crédits | DIY SMB, pas d'intégration profonde | [Chatbase](https://www.chatbase.co/pricing) |

### Marché
15,12 Md$ (2026) -> 47,82 Md$ (2030, CAGR 25,8 %) [MarketsandMarkets](https://www.marketsandmarkets.com/Market-Reports/ai-for-customer-service-market-244430169.html). Support = 32,2 % de l'IA agentique [Evolance](https://evolvancemarketresearch.com/reports/agentic-ai-for-customer-support-automation-market/).

### Adoption
88 % des contact centers utilisent de l'IA, mais seulement 25 % l'ont intégrée au workflow [USAN]. Taux de résolution moyen industrie: **44,8 %** [Groovehq]. Cout IA 0,50 a 0,70 $ vs humain 6 a 8 $ par interaction [Teneo/IBM]. 46 % des clients: l'IA "rarement ou jamais" résout [Groovehq]. 51 % des orgs ont subi des conséquences négatives de l'imprécision IA [McKinsey].

### Tendance pricing
Bascule du per seat vers per resolution / per conversation. Mais "resolution" est définie différemment par chaque vendeur (risque d'audit). Gartner (jan 2026): cout/résolution GenAI > 3 $ d'ici 2030, au dessus de certains humains offshore [Gartner].

### Douleurs exploitables
Hallucination (#1 risque), lock in (Ada exige Zendesk/Salesforce), pricing opaque, désert PME (plancher 30 a 50k$/an), sources de connaissance restreintes, boite noire, résidence des données (aucun OSS self host production grade).

Sources completes: voir liste en bas.

---

## Rapport 2, Slot OSS (ouvert ou pris ?)

### Verdict: OUVERT.

| Projet | Stars | Licence | Vrai agent support autonome ? | URL |
|---|---|---|---|---|
| Dify | ~144k | Apache + restriction SaaS | Non (builder) | [gh](https://github.com/langgenius/dify) |
| Langflow | ~149k | MIT | Non (builder) | [gh](https://github.com/langflow-ai/langflow) |
| n8n | ~130k | Sustainable Use (pas OSI) | Non | [n8n](https://n8n.io) |
| RAGFlow | ~82k | Apache 2.0 | Non (moteur) | [gh](https://github.com/infiniflow/ragflow) |
| Chatwoot | ~30k | MIT + **Captain payant** | Partiel, IA payante | [gh](https://github.com/chatwoot/chatwoot) |
| Onyx | ~30k | MIT CE + EE | Partiel, orienté interne | [gh](https://github.com/onyx-dot-app/onyx) |
| Botpress | ~14,7k | MIT (SDK) | Non, cloud first | [gh](https://github.com/botpress/botpress) |
| Rasa | ~21k | Apache (maintenance) | Non, framework | [gh](https://github.com/rasahq/rasa) |
| Typebot | ~10k | AGPL | Non (form builder) | [gh](https://github.com/baptisteArno/typebot.io) |
| Zammad | ~4k | MIT | Non (helpdesk sans IA) | [gh](https://github.com/zammad/zammad) |
| FreeScout | ~3k | AGPL | Non (helpdesk sans IA) | [gh](https://github.com/freescout-helpdesk/freescout) |

**Le gap:** produit entierement OSS (MIT/Apache), self host, combinant inbox omnicanale + RAG + boucle agent autonome (déflection 50 %+) + handoff contextuel + framework d'actions, en un Docker Compose, sans paywall IA.

**Sous trous:** le trou Chatwoot (IA payante), le trou souveraineté UE (zéro egress, RGPD natif), le trou prix PME/ETI.

**Stratégie licence gagnante:** MIT/Apache cœur (stars, confiance) + EE propriétaire (SSO/RBAC) pour le revenu. Mais moat de Zolv = agent 100 % OSS (anti Chatwoot). Reco: **Apache 2.0** sur tout, revenu via cloud + support + connecteurs.

---

## Rapport 3, Architecture technique recommandée

Stack pour dev solo Python/FastAPI + React + Postgres (vérifié, 3 votes sur les claims contestés):

| Couche | Pick | Source |
|---|---|---|
| Orchestration | **LangGraph** (graphe cyclique, interrupt_before HITL, PostgresSaver) | [Speakeasy](https://www.speakeasy.com/blog/ai-agent-framework-comparison) |
| Vector store | **pgvector** HNSW + hybride BM25 (< 10M vecteurs, 11ms p50) | [Markaicode](https://markaicode.com/vs/qdrant-vs-pgvector/) |
| Chunking | Recursive 400 a 512 tokens, overlap 10 a 20 % | [Firecrawl](https://www.firecrawl.dev/blog/best-chunking-strategies-rag) |
| Embeddings | text-embedding-3-small ou bge-m3 (self host, multilingue) | [kapa.ai](https://www.kapa.ai/blog/how-to-build-a-rag-pipeline-from-scratch-in-2026) |
| Rerank | cross-encoder ms-marco-MiniLM-L-6-v2 (+15 a 25 %) | [Blockchain Council](https://www.blockchain-council.org/ai/production-ready-rag-pipeline-vector-databases-chunking-embeddings-retrieval-tuning/) |
| Éval offline | RAGAS + DeepEval (gate CI) | [Dextralabs](https://dextralabs.com/blog/production-rag-in-2025-evaluation-cicd-observability/) |
| Garde fous | NeMo Guardrails | [SwiftFlutter](https://swiftflutter.com/reducing-ai-hallucinations-12-guardrails-that-cut-risk-immediately) |
| Observabilité | Langfuse self host (ou Laminar, Apache 2.0, plus léger) | [Laminar](https://laminar.sh/article/langfuse-alternatives-2026) |
| Queue | Arq + Redis (async natif, 80 Mo vs 2,5 Go Celery pour 50 appels) | [Dquan](https://dangquan1402.github.io/llm-engineering-notes/2026/04/02/lightweight-task-queues-for-llm-apps.html) |
| Routing LLM / BYO key | LiteLLM Proxy (100+ providers, fallback) | [LiteLLM](https://github.com/BerriAI/litellm/) |
| Packaging | Docker Compose 6 a 8 services | [LiteLLM deploy](https://docs.litellm.ai/docs/proxy/deploy) |

**Canaux:** widget React (SSE/WS), email (Mailgun inbound), Telegram (aiogram), Slack (Events API), WhatsApp (Twilio). **HITL:** LangGraph interrupt_before + PostgresSaver, corrections loggées en Postgres, recalibrage ECE. **EU AI Act Article 14** (oversight humain) exigible 2026-08-02.

Note de vérification: claim "OpenAI a acquis Promptfoo" NON corroboré (1 seule source), écarté.

---

## Rapport 4, Directions alternatives (sourcé)

| Direction | Incumbent | OSS | Stars | Monétisation | Difficulté | Verdict |
|---|---|---|---|---|---|---|
| SDR/outbound | 11x (350M$), Artisan, Clay (3,1Md$) | Knotie (~50) | Faible | Per meeting | Tres haute | Eviter (data, légal, scandale 11x) |
| Knowledge/RAG | Glean (7,2Md$, 300M$ ARR) | Onyx 17k, RAGFlow 62k | **Fort** | Open core 20$/user | Moyenne | Fort mais encombré |
| Back office ops | Zapier, Lindy | n8n 177k | Fort plafond | Fair code | Haute | Eviter horizontal |
| Lead qual inbound | Drift, Qualified (Salesforce) | Chatwoot | Moyen | Per lead | Moyen bas | Module, pas standalone |
| Framework vs produit | Dify, Lindy | Dify 131k, CrewAI 52k | Tres fort (framework) | Stars ≠ revenu | Haute | Open core produit = sweet spot |
| Vertical e-commerce | Sierra, Decagon, Gorgias | Aucune niche | Moyen a fort | Per ticket 0,50 a 1$ | Moyenne | Meilleur revenu, wedge possible |

Reco de l'agent: top 3 = (1) support vertical e-commerce open core, (2) knowledge/RAG si stars > revenu, (3) plateforme open core support + lead qual.

Données ROI vertical: IA verticale = 2,3x ROI vs générique, CAGR 36,5 % vs 18,9 % [actgsys](https://actgsys.com/en/blog/vertical-ai-agents-industry-specific-2026).

---

## Rapport 5, Viralité OSS, monétisation, noms

### Pourquoi un repo agent perce (cas réels)
- **OpenClaw**: 9k -> 60k stars en jours, 210k+ en février 2026. Drivers: démo voix bout en bout, archi hackable (gateway propre), positionnement "agents sur tes canaux" [Medium](https://medium.com/@Micheal-Lanham/210-000-github-stars-in-10-days-what-openclaws-architecture-teaches-us-about-building-personal-ai-dae040fab58f).
- **Paperclip**: 30k stars en 3 semaines, concept "zero-human company" [OSSInsight](https://ossinsight.io/blog/zero-human-company-2026).
- **n8n**: +112k stars en 2025, record annuel, 40M$ ARR, 2,5Md$ valo [Socket.dev](https://socket.dev/blog/n8n-tops-2025-javascript-rising-stars).
- **OpenHands**: 60k stars -> 18,8M$ Series A en 18 mois [BusinessWire](https://www.businesswire.com/news/home/20251118768131/en/OpenHands-Raises-$18.8M-Series-A-to-Bring-Open-Source-Cloud-Coding-Agents-to-Enterprises).

Patterns: concept résonnant > feature, démo qui marche en 30s, archi hackable, self host/BYO key, timing, OSS + cloud des le jour 1.

### Monétisation open core
n8n: ~55 % cloud, 30 % entreprise, 15 % embed. Conversion freemium 2 a 5 % (Slack/Dropbox 10 a 15 % en croissance). 35 % des clients 100k$+ démarrent gratuit (Confluent). [Monetizely](https://www.getmonetizely.com/articles/monetizing-open-source-software-pricing-strategies-for-open-core-saas)

### Disponibilité des noms

| Nom | Conflit ? | Verdict |
|---|---|---|
| Helpward | Faible mais fade | Possible, peu différenciant |
| Resolvd | resolvd.ai société active | **Eviter** |
| Servio | Plusieurs sociétés | **Eviter** |
| Frontline | getfrontline.ai actif + Microsoft/Zebra | **Eviter** |
| Maon | Deux sociétés (Crunchbase) | **Eviter** |
| **Zolv** | Aucun produit trouvé | **Probablement libre** |
| **Tolin** | Aucun trouvé | **Probablement libre** |
| **Dreso** | Aucun trouvé | **Probablement libre** |

Best effort (recherche web), vérifier registrar + USPTO avant de figer.

---

## Liste complete des sources

Voir les URLs inline ci dessus et la section 19 du `CAHIER-DES-CHARGES.md`. Domaines clés: marketsandmarkets.com, evolvancemarketresearch.com, gartner.com, groovehq.com, neomanex.com, lorikeetcx.ai, chatwoot.com, github.com (dify, langflow, ragflow, onyx, chatwoot, litellm), speakeasy.com, markaicode.com, firecrawl.dev, dextralabs.com, swiftflutter.com, laminar.sh, ossinsight.io, socket.dev, actgsys.com, getmonetizely.com, medium.com/@nocobase.
