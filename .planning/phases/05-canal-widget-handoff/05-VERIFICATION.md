---
phase: 05-canal-widget-handoff
verified: 2026-06-11T00:00:00Z
status: human_needed
score: 9/9 automated must-haves verified
human_verification:
  - test: "Ouvrir le widget dans un navigateur, taper une question, observer la progression token par token"
    expected: "La réponse apparaît progressivement, bulle assistant mise à jour token par token, pas en bloc"
    why_human: "Perception visuelle de la fluidité du streaming — impossible à vérifier sans browser"
  - test: "Embarquer le script widget sur une page tierce avec ses propres styles CSS globaux"
    expected: "Aucun clash de styles — le Shadow DOM isole complètement le widget"
    why_human: "Nécessite une page hôte tierce réelle pour valider l'isolation Shadow DOM"
  - test: "Poser une question via le widget, recharger la page, poser une nouvelle question"
    expected: "La conversation reprend avec le même conversation_id (localStorage persiste)"
    why_human: "Interaction navigateur multi-chargement, requiert session browser réelle"
  - test: "Boucle handoff complète : question faible-confiance via widget → inbox humaine → réponse humaine"
    expected: "Conversation apparaît dans /admin-inbox/ avec historique + brouillon agent; humain envoie réponse, statut passe à resolved"
    why_human: "Flux multi-surface (widget + inbox SPA) — nécessite UI browser et LLM réel (ou mock complet)"
  - test: "Vérifier la copy française dans le widget (titre, placeholder, notice escalade, erreur réseau)"
    expected: "Tous les libellés sont en français conformes à l'UI-SPEC"
    why_human: "Revue visuelle de la copy — non extractible automatiquement depuis le bundle IIFE compilé"
  - test: "Naviguer dans l'inbox SPA via /admin-inbox/, saisir la clé admin, sélectionner une conversation escaladée"
    expected: "Liste visible, clic sur item → colonne droite affiche historique + brouillon + bar confiance + sources"
    why_human: "Rendu SPA React dans un browser réel requis"
---

# Phase 05: Canal Widget + Handoff Verification Report

**Phase Goal:** Un client final pose une question via le widget et reçoit une réponse streamée ; une conversation escaladée atterrit dans une inbox humaine avec l'historique complet et le brouillon de l'agent, où un humain peut répondre.

**Verified:** 2026-06-11
**Status:** human_needed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | POST /chat retourne un StreamingResponse SSE avec rate-limit et CORS | VERIFIED | `src/routers/chat.py` — `@limiter.limit(settings.CHAT_RATE_LIMIT)`, `StreamingResponse(media_type="text/event-stream")`, CORS middleware dans `main.py` |
| 2 | Le conversation_id est émis par le serveur (UUID4) et inclus dans l'event `done` | VERIFIED | `chat.py` ligne 74 `conv_id = body.conversation_id or _uuid_mod.uuid4()`; ligne 117 `sse_event = {**sse_event, "conversation_id": str(conv_id)}` |
| 3 | Les tokens LLM sont streamés via `graph.astream(stream_mode=["values","custom"])` + `safe_stream_writer` | VERIFIED | `streaming.py` lignes 53-57; `draft.py` ligne 86 `stream_writer({"type": "token", "delta": delta})`; `stream_util.py` pattern no-op |
| 4 | Le widget parse le SSE via ReadableStream (fetch POST) et met à jour la bulle token par token | VERIFIED | `useChat.ts` — `fetch POST /chat`, `getReader()`, boucle sur blocs `\n\n`, handlers `token`/`done`/`escalated`/`error` |
| 5 | Le widget se monte en Shadow DOM avec data-attributes et produit un bundle IIFE | VERIFIED | `main.tsx` `attachShadow({mode:"open"})`, `readConfig()` lit `dataset.*`, `vite.config.ts` formats `["iife"]`, `dist/widget.iife.js` présent |
| 6 | GET /admin/inbox liste les conversations escaladées (protégé X-Admin-Key) | VERIFIED | `admin_inbox.py` `GET /admin/inbox` filtré `status == "escalated"`, `require_admin_key` timing-safe |
| 7 | GET /admin/inbox/{id} retourne historique complet + draft | VERIFIED | `admin_inbox.py` lignes 88-100 — retourne `{id, status, draft, messages:[{role, content, created_at}]}` |
| 8 | POST /admin/inbox/{id}/reply persiste la réponse humaine et clôt la conversation (resolved) | VERIFIED | `admin_inbox.py` lignes 120-136 — `Message(role="human")` + `update(status="resolved")` en transaction |
| 9 | Table `messages` existe (migration 0005) avec FK CASCADE et index composite | VERIFIED | `alembic/versions/0005_messages.py` — `create_table("messages")`, `ForeignKey("conversations.id", ondelete="CASCADE")`, index `ix_messages_conversation_created` |

**Score:** 9/9 automated truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/routers/chat.py` | POST /chat SSE, rate-limit, CORS, DoS bounds | VERIFIED | StreamingResponse, `@limiter.limit`, `max_length=2000`, `safe_citation_url` XSS filter |
| `src/agent/streaming.py` | `run_agent_stream` astream custom+values | VERIFIED | `stream_mode=["values","custom"]`, yields token/done/escalated/error events |
| `src/agent/stream_util.py` | `safe_stream_writer()` no-op hors contexte | VERIFIED | try/except RuntimeError → `_noop` — confirmé conforme au fix commit 9fb138c |
| `src/agent/nodes/draft.py` | Token streaming via `safe_stream_writer()` + `acompletion(stream=True)` | VERIFIED | Accumule tokens, push `{"type":"token","delta":delta}` via writer |
| `src/routers/admin_inbox.py` | list/detail/reply + X-Admin-Key | VERIFIED | 3 routes, auth via `require_admin_key` Depends, DoS `max_length=5000` |
| `src/models/message.py` | ORM Message (id, conversation_id FK, role, content, created_at) | VERIFIED | Modèle complet avec UUID, ForeignKey CASCADE, index |
| `src/models/__init__.py` | `Message` importé dans Base registry | VERIFIED | `from src.models.message import Message` + `__all__` |
| `alembic/versions/0005_messages.py` | Migration table messages + index | VERIFIED | `create_table("messages")` + `create_index("ix_messages_conversation_created")` |
| `src/main.py` | chat + admin_inbox routers montés + StaticFiles conditionnels | VERIFIED | `include_router(chat.router)`, `include_router(admin_inbox.router)`, mounts `os.path.isdir` guard |
| `src/rate_limit.py` | `limiter` slowapi Redis storage | VERIFIED | `Limiter(key_func=get_remote_address, storage_uri=settings.REDIS_URL)` |
| `src/routers/admin_auth.py` | `require_admin_key` timing-safe | VERIFIED | `secrets.compare_digest` |
| `frontend/widget/vite.config.ts` | IIFE build, formats `["iife"]` | VERIFIED | `formats: ["iife"]`, `cssCodeSplit: false`, React inline |
| `frontend/widget/src/main.tsx` | Shadow DOM, CSS inline, data-attributes | VERIFIED | `attachShadow`, `?inline` CSS, `dataset.api/accent/title/position` |
| `frontend/widget/src/hooks/useChat.ts` | SSE fetch ReadableStream + localStorage resume | VERIFIED | `fetch POST`, `getReader()`, `localStorage.setItem(STORAGE_KEY, convId)` |
| `frontend/widget/dist/widget.iife.js` | Bundle IIFE construit | VERIFIED | Fichier présent dans `dist/` |
| `frontend/inbox/src/hooks/useInbox.ts` | fetch GET /admin/inbox avec X-Admin-Key | VERIFIED | `fetch("/admin/inbox", {headers: {"X-Admin-Key": adminKey}})` |
| `frontend/inbox/src/hooks/useConversation.ts` | fetch detail + submitReply POST /reply | VERIFIED | fetch `/admin/inbox/${id}` + POST `/admin/inbox/${id}/reply` |
| `frontend/inbox/dist/` | SPA build présent | VERIFIED | `dist/assets/` + `index.html` présents |
| `Dockerfile` | stage frontend-builder + COPY dist | VERIFIED | `FROM node:22-alpine AS frontend-builder`, COPY widget/dist + inbox/dist |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `src/routers/chat.py` | `src/agent/streaming.run_agent_stream` | import + `async for sse_event in run_agent_stream(...)` | WIRED | Ligne 98 — response complète utilisée |
| `src/agent/streaming.py` | `graph.astream(stream_mode=["values","custom"])` | `build_graph` + astream | WIRED | Lignes 47-57 |
| `src/agent/nodes/draft.py` | token SSE via `safe_stream_writer()` | `stream_writer({"type":"token","delta":delta})` | WIRED | Ligne 86 |
| `frontend/widget/src/hooks/useChat.ts` | `POST {apiBase}/chat` | fetch ReadableStream | WIRED | `fetch(\`${apiBase}/chat\`, {method:"POST",...})` |
| `frontend/widget/src/main.tsx` | Shadow DOM + React mount | `attachShadow` + `createRoot` | WIRED | Lignes 40-78 |
| `frontend/inbox/src/hooks/useInbox.ts` | `GET /admin/inbox` | fetch X-Admin-Key | WIRED | `fetch("/admin/inbox", {headers: {"X-Admin-Key": adminKey}})` |
| `frontend/inbox/src/hooks/useConversation.ts` | `POST /admin/inbox/{id}/reply` | fetch X-Admin-Key | WIRED | Pattern `/reply` dans submitReply |
| `src/main.py` | StaticFiles widget + inbox | `os.path.isdir` guard + mount | WIRED | `/widget` et `/admin-inbox` montés conditionnellement |

---

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|--------------|--------|--------------------|--------|
| `useChat.ts` messages | `messages: ChatMessage[]` | SSE tokens depuis `run_agent_stream` → `acompletion(stream=True)` LiteLLM | Oui — tokens LLM réels accumulés en bulle assistant | FLOWING |
| `admin_inbox.py GET /inbox` | `convs` | `session.execute(select(Conversation).where(status=="escalated"))` | Oui — requête DB réelle | FLOWING |
| `admin_inbox.py GET /inbox/{id}` | `conv.draft`, `msgs` | `session.get(Conversation, id)` + `select(Message)` | Oui — requêtes DB réelles | FLOWING |
| `useInbox.ts` conversations | `conversations: ConversationSummary[]` | `fetch("/admin/inbox")` → DB query | Oui — données API réelles | FLOWING |

---

### Behavioral Spot-Checks

| Behavior | Check | Status |
|----------|-------|--------|
| `safe_stream_writer()` retourne `_noop` hors contexte LangGraph (fix commit 9fb138c) | `safe_stream_writer()` wraps `get_stream_writer()` dans try/except RuntimeError → retourne `_noop` | PASS — logique présente dans `stream_util.py`, aucune propagation de l'exception |
| Bundle IIFE buildé et présent | `frontend/widget/dist/widget.iife.js` existe | PASS |
| Bundle inbox SPA buildé | `frontend/inbox/dist/assets/` + `index.html` existent | PASS |
| Migration 0005 chaîne correcte (`down_revision = "0004"`) | `0005_messages.py` ligne `down_revision = "0004"` | PASS |
| Citations XSS-safe (scheme http/https uniquement) | `safe_citation_url()` dans `chat.py` filtre `javascript:`, `data:` etc. | PASS |
| `rel="noopener noreferrer"` sur liens citations widget | `CitationChip.tsx` ligne 33 | PASS |
| Clé admin jamais en localStorage dans inbox | `useInbox.ts` — state React uniquement, aucun `localStorage.setItem` | PASS |

Step 7b: Tests Python (suite complète réelle confirmée par le contexte de la tâche) — 125 passed, 3 skipped, 0 failed, 87% coverage sur Postgres réel.

---

### Requirements Coverage

| Requirement | Plans | Description | Status | Evidence |
|-------------|-------|-------------|--------|---------|
| CHAN-01 | 04 | Widget chat embeddable | SATISFIED | Shadow DOM `main.tsx`, data-attributes, IIFE `dist/widget.iife.js` |
| CHAN-02 | 02, 04 | Widget streame la réponse (SSE/WebSocket) | SATISFIED | `run_agent_stream` + `astream` custom mode + `useChat.ts` ReadableStream parser |
| CHAN-03 | 02 | Endpoint API public `/chat` | SATISFIED | `POST /chat` StreamingResponse, rate-limit slowapi, CORS, DoS bounds |
| HAND-01 | 03, 05 | Conversations escaladées → inbox humaine | SATISFIED | `GET /admin/inbox` + inbox SPA `useInbox.ts` |
| HAND-02 | 03, 05 | Humain reçoit historique complet + brouillon | SATISFIED | `GET /admin/inbox/{id}` retourne `{draft, messages[]}` + `useConversation.ts` affiche le détail |

Aucun requirement orphelin — les 5 IDs mappés dans REQUIREMENTS.md correspondent exactement aux 5 IDs déclarés dans les plans.

---

### Anti-Patterns Found

| File | Pattern | Severity | Impact |
|------|---------|----------|--------|
| `src/routers/admin_inbox.py` — `get_conversation_detail` | `confidence` non persistée en v0 (commentaire l. 73) | Info | Valeur absente dans la réponse JSON — inbox React tolère son absence (SUMMARY confirmé) ; non bloquant |

Aucun stub, return null, TODO bloquant, ou dangerouslySetInnerHTML détecté dans le code serveur ou les composants frontend.

---

### Human Verification Required

#### 1. Streaming token-par-token visible

**Test:** Ouvrir le widget dans un navigateur (via `script src="…/widget/widget.iife.js" data-api="http://localhost:8000"`), poser une question présente dans la KB.
**Expected:** La réponse de l'agent apparaît progressivement — chaque token s'ajoute dans la bulle assistant au fur et à mesure, pas en bloc à la fin.
**Why human:** Fluidité perceptuelle du streaming — impossible à vérifier sans browser et rendu DOM réel.

#### 2. Isolation Shadow DOM sur page hôte tierce

**Test:** Embarquer le script widget sur une page HTML avec des styles CSS globaux agressifs (font, couleur, z-index).
**Expected:** Le widget conserve ses styles propres sans clash — Shadow DOM isole complètement.
**Why human:** Nécessite une page hôte tierce réelle et inspection visuelle.

#### 3. Reprise de conversation après rechargement (localStorage)

**Test:** Poser une question, noter le conversation_id dans DevTools → localStorage, recharger la page, poser une nouvelle question.
**Expected:** La deuxième requête inclut le même conversation_id — la conversation se poursuit côté serveur.
**Why human:** Interaction navigateur multi-chargement, session state réel requis.

#### 4. Boucle handoff complète end-to-end

**Test:** 
1. Envoyer via le widget un message qui déclenchera une escalade (confiance < seuil).
2. Ouvrir `/admin-inbox/` dans un autre onglet, saisir la clé admin.
3. Vérifier que la conversation escaladée apparaît dans la liste.
4. Cliquer sur la conversation — vérifier que l'historique complet s'affiche, le brouillon de l'agent est visible, la barre de confiance est présente.
5. Rédiger une réponse dans `ReplyBox`, cliquer "Envoyer et clôturer".
6. Vérifier que la conversation disparaît de la liste (statut `resolved`).

**Expected:** Flux complet sans erreur — widget → escalade DB → inbox SPA → réponse humaine → resolved.
**Why human:** Flux multi-surface (widget + inbox SPA + LLM ou mock complet) — requiert UI browser réelle.

#### 5. Copy française et accessibilité clavier

**Test:** Naviguer dans le widget uniquement au clavier (Tab, Enter, Escape). Vérifier tous les libellés (titre, placeholder, notice escalade "Un humain va vous répondre", erreur réseau "Impossible de joindre le serveur").
**Expected:** Copy 100% en français conforme à l'UI-SPEC ; focus visible à chaque étape ; Escape ferme le panneau.
**Why human:** Revue visuelle + interaction clavier — le bundle IIFE compilé ne permet pas d'extraire les strings automatiquement de façon fiable.

#### 6. Inbox SPA navigable

**Test:** Accéder à `/admin-inbox/` via un navigateur. Saisir la clé admin. Sélectionner une conversation escaladée.
**Expected:** Liste en colonne gauche, détail (historique + draft + confidence + sources) en colonne droite, ReplyBox fonctionnelle.
**Why human:** Rendu SPA React dans browser réel — aucun test JS E2E en v0 (confirmé par 05-VALIDATION.md).

---

### Gaps Summary

Aucun gap bloquant. Tous les must-haves automatiquement vérifiables sont confirmés :

- Le pipeline SSE bout en bout est câblé (backend → streaming → router → widget ReadableStream).
- Le modèle `safe_stream_writer()` / no-op (fix commit 9fb138c) est en place dans `stream_util.py` — les tests unitaires ne propagent pas de RuntimeError.
- La table `messages` (migration 0005) existe avec FK CASCADE et index composite.
- L'inbox admin (list/detail/reply) est protégée par X-Admin-Key timing-safe.
- Les deux frontends ont leur dist buildé (`widget.iife.js`, inbox `assets/index.html`).
- Le Dockerfile multi-stage copie les deux dist dans l'image finale.
- La couverture de tests est à 87% (objectif 80% atteint).

Les 6 items human_needed correspondent aux vérifications visuelles et d'interaction browser explicitement différées par l'utilisateur lors de la tâche 05-05 (checkpoint Plan 05 Task 4, documenté dans `05-VALIDATION.md` section Manual-Only Verifications). Ce sont des validations UX/visuelles, pas des lacunes de code.

---

_Verified: 2026-06-11_
_Verifier: Claude (gsd-verifier)_
