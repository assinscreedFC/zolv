# Phase 5: Canal widget + handoff - Context

**Gathered:** 2026-06-11
**Status:** Ready for planning
**Mode:** Smart discuss (autonomous) — 4 grey areas, all recommended answers accepted

<domain>
## Phase Boundary

Un client final pose une question via un widget chat embeddable et reçoit une réponse
**streamée** ; l'endpoint public `POST /chat` exécute l'agent (Phase 4) ; une conversation
escaladée (faible confiance) atterrit dans une **inbox humaine** avec l'historique complet
et le brouillon de l'agent, où un humain peut répondre.

Couvre CHAN-01, CHAN-02, CHAN-03, HAND-01, HAND-02. **N'inclut PAS** les autres canaux
(email/Telegram/Slack/WhatsApp = CHAN-04..07, v1), ni le dashboard/éval (Phase 6).
**Phase large** (3 sous-systèmes : streaming backend + widget JS + inbox) — split possible au planning.
</domain>

<decisions>
## Implementation Decisions

### GA1 — Endpoint /chat public & streaming (CHAN-02, CHAN-03)
- **Transport = SSE** via FastAPI `StreamingResponse` (media_type `text/event-stream`). Plus simple que WebSocket, passe partout en HTTP, s'aligne sur le streaming LangGraph/LiteLLM.
- **Vraie diffusion de tokens** : nouveau chemin `run_agent_stream(...)` qui streame les tokens du nœud `draft` via LiteLLM streaming (`acompletion(stream=True)`). Les étapes classify/retrieve/guardrail émettent des events de statut, pas du texte. Honore le critère « les tokens arrivent progressivement ».
- **Sécurité endpoint PUBLIC** (pas de X-Admin-Key) : rate-limiting (par IP + conversation_id), **CORS allowlist** (origines autorisées en config), `conversation_id` émis/validé côté serveur. Bornes DoS sur la longueur du message (réutiliser le pattern `/admin/agent`). Pas de PII loggée.
- **Intégration décision** : `/chat` exécute l'agent ; si `auto_sent` → stream la réponse + sources ; si `escalated` → stream/renvoie un message « un humain va vous répondre » ET crée l'entrée inbox (status=escalated, draft persisté).

### GA2 — Packaging & embed du widget (CHAN-01)
- **React + Vite library build** → un seul bundle IIFE/UMD servi à `/widget.js`, injecté via `<script src=".../widget.js" data-...></script>`.
- **Emplacement** : workspace npm `frontend/widget/` (Vite). Le build (`frontend/widget/dist/`) est servi par FastAPI (StaticFiles ou route dédiée). Premier code JS du repo (jusque-là Python-only).
- **Isolation CSS = Shadow DOM** : le widget monte son UI dans un shadow root → zéro clash de styles avec la page hôte.
- **Config par data-attributes** sur le script tag : `data-api` (base URL API), `data-site` (clé site optionnelle), couleur/accent. Pas d'objet global.

### GA3 — UX chat (CHAN-01/02)
- **UI** : bulle flottante (coin) qui ouvre un panneau de chat : liste de messages, champ de saisie, indicateur de frappe pendant le streaming.
- **Citations affichées au client final** : titres/liens des sources sous la réponse (la confiance/traçabilité est la core value du produit).
- **UX escalade** : afficher un message clair « un humain va vous répondre » quand la conversation escalade.
- **Persistance** : `conversation_id` stocké en `localStorage` → reprise de la conversation au rechargement de page.

### GA4 — Inbox humaine / handoff (HAND-01, HAND-02)
- **Surface** : endpoints `/admin` (auth X-Admin-Key existante) — liste des conversations escaladées + détail — **plus une page admin minimale** (même toolchain React/Vite que le widget, build séparé).
- **Contenu du détail** : historique complet des messages + brouillon de l'agent + score de confiance + sources citées.
- **Action humaine v0** : l'humain peut **lire ET envoyer une réponse** depuis l'inbox ; l'envoi clôt la conversation (`status=resolved`). Ferme la boucle handoff.
- **Stockage historique** : **migration 0005 `messages`** (`id`, `conversation_id` FK, `role` {user,assistant,human}, `content`, `created_at`). L'agent (Phase 4) persiste son état dans le checkpoint LangGraph ; la table `messages` stocke l'historique lisible pour l'inbox et la reprise widget.

### Claude's Discretion
- Lib de rate-limiting (slowapi vs implémentation Redis maison via l'Arq/Redis existant) et limites exactes.
- Format précis des events SSE (event types : token, status, done, error ; JSON shape).
- Découpage du module backend (`src/routers/chat.py`, `src/routers/admin_inbox.py`, `src/agent/streaming.py`).
- Structure interne du widget React (composants), thème par défaut, accent par défaut.
- Comment l'historique alimente le contexte agent (passer l'historique au state vs stateless par message en v0).
- Outillage build (pin Vite/React versions), intégration du build au `docker compose` / Dockerfile.
- Schéma précis de `messages` au-delà des champs cœur ; indexation.
</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/agent/runner.py::run_agent(...)` (Phase 4) — exécute le graphe ; à étendre avec `run_agent_stream(...)` pour SSE.
- `src/agent/graph.py` — graphe 5 nœuds ; le nœud `draft` appelle LiteLLM (à passer en `stream=True` pour la diffusion).
- `src/models/conversation.py` + migration 0004 — table `conversations` (status open/auto_sent/escalated/…). Ajouter `resolved`. thread_id LangGraph = conversation.id.
- `src/routers/admin_auth.py` — auth X-Admin-Key timing-safe, réutilisée par les endpoints inbox.
- `src/routers/admin_agent.py` (Phase 4) — pattern endpoint + bornes message (min_length=1, max_length=2000) à reprendre pour `/chat`.
- `src/main.py` — montage routers + lifespan (checkpointer) ; monter `/chat`, inbox, StaticFiles widget, configurer CORS.
- `src/config.py::settings` — ajouter origines CORS, limites rate-limit, chemins assets.
- `src/rag/models.py::RankedPassage` — porte les champs source pour l'affichage citations côté widget.

### Established Patterns
- Migrations Alembic typées (`op.execute` réservé aux fonctions SQL) → migration 0005 `messages`.
- Tests pytest sur **vrai Postgres** (pas de mock DB) ; LLM/HTTP mockés via `pytest_httpx` ; LiteLLM 1.88.1 nécessite `litellm.disable_aiohttp_transport = True` pour l'interception.
- Endpoints sous `src/routers/`, bornes DoS, jamais de PII loggée.
- Tests SSE : consommer le flux via httpx AsyncClient streaming.

### Integration Points
- Nouveau `src/routers/chat.py` (public, SSE) + `src/routers/admin_inbox.py` (X-Admin-Key).
- Nouveau `src/agent/streaming.py` (run_agent_stream).
- Nouveau workspace `frontend/widget/` (Vite, React) + build admin inbox page.
- Migration `0005_messages.py`.
- FastAPI : CORS middleware + StaticFiles pour `/widget.js` et la page admin.
- `docker-compose.yml` / Dockerfile : étape de build du widget.
</code_context>

<specifics>
## Specific Ideas

- Streaming « tokens progressifs » exigé par le critère de succès #2 → vrai token streaming, pas pseudo-stream.
- `/chat` est le **premier endpoint public** (non-admin) du produit → sécurité (rate-limit, CORS, bornes, pas de PII) traitée comme high.
- Premier code frontend JS dans un repo jusque-là Python — introduire la toolchain proprement (workspace isolé, build reproductible, intégré au self-host Docker).
- Souveraineté : widget servi depuis l'infra (pas de CDN tiers), zéro egress.
</specifics>

<deferred>
## Deferred Ideas

- Canaux email / Telegram / Slack / WhatsApp (CHAN-04..07) — v1.
- Dashboard métriques + éval RAGAS — Phase 6.
- Auth/rôles inbox multi-agents, notifications temps réel d'escalade — au-delà v0.
- Reprise multi-tour avancée / mémoire longue conversation — au-delà v0.
- WebSocket bidirectionnel — SSE suffit en v0.
</deferred>
