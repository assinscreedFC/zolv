# Phase 5: Canal widget + handoff — Research

**Researched:** 2026-06-11
**Domain:** SSE streaming / FastAPI / LangGraph custom events / Vite IIFE / Shadow DOM / Slowapi / Alembic migration
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**GA1 — Endpoint /chat public & streaming (CHAN-02, CHAN-03)**
- Transport = SSE via FastAPI `StreamingResponse` (media_type `text/event-stream`).
- Vraie diffusion de tokens : nouveau `run_agent_stream(...)` — tokens du nœud `draft` via LiteLLM `acompletion(stream=True)`. classify/retrieve/guardrail émettent des events de statut.
- Sécurité endpoint PUBLIC : rate-limiting (par IP + conversation_id), CORS allowlist (origines en config), `conversation_id` émis/validé côté serveur. Bornes DoS sur longueur message. Pas de PII loggée.
- `/chat` exécute l'agent ; `auto_sent` → stream réponse + sources ; `escalated` → stream message « un humain va vous répondre » + crée entrée inbox (status=escalated, draft persisté).

**GA2 — Packaging & embed widget (CHAN-01)**
- React + Vite library build → un seul bundle IIFE/UMD servi à `/widget.js`, via `<script src=".../widget.js" data-...>`.
- Workspace `frontend/widget/` (Vite). Build servi par FastAPI (StaticFiles ou route dédiée).
- Isolation CSS = Shadow DOM. Config par data-attributes.

**GA3 — UX chat (CHAN-01/02)**
- Bulle flottante, indicateur de frappe pendant streaming, citations sous la réponse, message d'escalade, `conversation_id` en `localStorage`.

**GA4 — Inbox humaine / handoff (HAND-01, HAND-02)**
- Endpoints `/admin` (X-Admin-Key) : liste + détail conversations escaladées.
- Page admin minimale React/Vite, build séparé (`frontend/inbox/`).
- Contenu détail : historique complet + brouillon agent + score confiance + sources.
- Action : humain envoie réponse → `status=resolved`.
- Migration 0005 `messages` (`id`, `conversation_id` FK, `role` {user,assistant,human}, `content`, `created_at`).

### Claude's Discretion

- Lib rate-limiting (slowapi vs implémentation Redis maison) et limites exactes.
- Format précis des events SSE (event types : token, status, done, error ; JSON shape).
- Découpage module backend (`src/routers/chat.py`, `src/routers/admin_inbox.py`, `src/agent/streaming.py`).
- Structure interne widget React (composants), thème par défaut.
- Comment l'historique alimente le contexte agent (stateless par message en v0 vs passer l'historique).
- Outillage build (pin Vite/React versions), intégration build au `docker compose` / Dockerfile.
- Schéma précis `messages` au-delà des champs cœur ; indexation.

### Deferred Ideas (OUT OF SCOPE)

- Canaux email / Telegram / Slack / WhatsApp (CHAN-04..07) — v1.
- Dashboard métriques + éval RAGAS — Phase 6.
- Auth/rôles inbox multi-agents, notifications temps réel d'escalade.
- Reprise multi-tour avancée / mémoire longue conversation.
- WebSocket bidirectionnel.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CHAN-01 | Client final peut poser une question via un widget chat embeddable | Vite library IIFE + Shadow DOM — sections Standard Stack + Architecture Patterns |
| CHAN-02 | Le widget streame la réponse de l'agent (SSE) | StreamingResponse + LangGraph `get_stream_writer` + litellm `acompletion(stream=True)` — section SSE Streaming |
| CHAN-03 | Endpoint API public `/chat` accepte un message et renvoie une réponse | `src/routers/chat.py` — section Don't Hand-Roll + Architecture Patterns |
| HAND-01 | Conversations à faible confiance escaladent vers une inbox humaine | Migration 0005 + `src/routers/admin_inbox.py` — section Architecture Patterns |
| HAND-02 | Humain reçoit historique complet + brouillon de l'agent à l'escalade | Table `messages` + `conversations.draft` — section Schema + Code Examples |
</phase_requirements>

---

## Summary

Phase 5 est le plus grand saut technique du projet à ce stade : il introduit le premier endpoint public, le premier streaming SSE réel, la première couche de persistance de messages, et le premier code frontend JavaScript du repo. Trois sous-systèmes indépendants (backend streaming, widget React/Vite, inbox admin) permettent un découpage en trois vagues parallélisables.

Le point technique le plus délicat est le streaming de tokens LangGraph avec un checkpointer Postgres actif. La solution correcte pour cette stack est d'utiliser `graph.astream(stream_mode=["values", "custom"])` avec `get_stream_writer()` dans `draft_node` pour pousser les tokens LiteLLM dans le flux LangGraph pendant que le checkpointer persiste normalement en fin de nœud. Cette approche est plus simple que `astream_events` (qui nécessite que litellm soit wrappé dans une LangChain ChatModel) et évite tout bypass du graphe.

Pour le rate-limiting, slowapi 0.1.9 est déjà installé dans l'environnement et s'intègre proprement à FastAPI avec Redis comme storage backend (la stack Redis/Arq est déjà en place). Le widget Vite doit être en mode library, génère un IIFE, et gère le CSS Shadow DOM via l'import `?inline`. L'inbox est une SPA Vite séparée servie comme fichiers statiques par FastAPI.

**Recommandation primaire :** Vague 1 = migration + backend pur Python (chat.py + admin_inbox.py + streaming.py). Vague 2 = widget React. Vague 3 = inbox React + intégration Docker.

---

## Standard Stack

### Core Python (déjà dans pyproject.toml)

| Library | Version | Purpose | Statut |
|---------|---------|---------|--------|
| fastapi | 0.136.3 | StreamingResponse + CORSMiddleware + StaticFiles | Déjà installé [VERIFIED: pyproject.toml] |
| litellm | 1.88.1 | `acompletion(stream=True)` — streaming LLM | Déjà installé [VERIFIED: pip show] |
| langgraph | 1.2.4 | `graph.astream()` + `get_stream_writer()` | Déjà installé [VERIFIED: pip show] |
| slowapi | 0.1.9 | Rate-limiting FastAPI — Redis storage backend | Déjà installé [VERIFIED: pip show] |
| redis | >=5,<6 | Storage backend pour slowapi (Arq Redis existant) | Déjà installé [VERIFIED: pyproject.toml] |
| sqlalchemy | 2.0.50 | Table `messages` + ORM | Déjà installé |
| alembic | 1.18.4 | Migration 0005 `messages` | Déjà installé |
| httpx | 0.28.1 | Tests SSE via `AsyncClient.stream()` | Déjà installé [VERIFIED: pip show] |

### Core JavaScript (nouveau — frontend/)

| Library | Version | Purpose | Pourquoi |
|---------|---------|---------|---------|
| vite | 5.4.21 | Build library IIFE + SPA admin | Dernière 5.x stable [VERIFIED: npm registry] |
| react | 18.3.1 | Composants widget + inbox | Dernière 18.x stable [VERIFIED: npm registry] |
| react-dom | 18.3.1 | Rendu DOM shadow root + SPA | Pair avec react |
| @vitejs/plugin-react | 4.7.0 | JSX transform + Fast Refresh | Dernière 4.x stable [VERIFIED: npm registry] |
| typescript | 5.9.3 | Type-safety composants | Dernière 5.x stable [VERIFIED: npm registry] |

> Contrainte UI-SPEC : "vite 5.x, react 18.x" — les versions 5.4.21 / 18.3.1 respectent ces ranges.
> Les versions latest npm (vite 8.x, react 19.x) sont hors contrainte UI-SPEC. [VERIFIED: 05-UI-SPEC.md]

**Installation widget:**
```bash
cd frontend/widget && npm init -y
npm install react@18.3.1 react-dom@18.3.1
npm install -D vite@5.4.21 @vitejs/plugin-react@4.7.0 typescript@5.9.3
```

**Installation inbox (identique):**
```bash
cd frontend/inbox && npm init -y
npm install react@18.3.1 react-dom@18.3.1
npm install -D vite@5.4.21 @vitejs/plugin-react@4.7.0 typescript@5.9.3
```

### À ajouter à pyproject.toml

```
slowapi==0.1.9    # déjà installé en env — à déclarer comme dépendance formelle
```

> slowapi 0.1.9 est présent dans l'environnement mais pas dans pyproject.toml. À ajouter.
> [VERIFIED: pip show slowapi + pyproject.toml]

---

## Architecture Patterns

### Recommended File-Level Decomposition

```
src/
  routers/
    chat.py              # PUBLIC — POST /chat (SSE), CORS, rate-limit, conversation_id
    admin_inbox.py       # ADMIN (X-Admin-Key) — GET /admin/inbox, GET /admin/inbox/{id}, POST /admin/inbox/{id}/reply
  agent/
    streaming.py         # run_agent_stream() — async generator SSE events
  models/
    message.py           # SQLAlchemy Message model (table messages)
  routers/
    admin_auth.py        # existant — réutilisé tel quel
alembic/versions/
  0005_messages.py       # migration — table messages + index

frontend/
  widget/                # Surface 1 — IIFE embeddable
    package.json
    tsconfig.json
    vite.config.ts       # lib mode, IIFE
    index.html           # dev harness
    src/
      main.tsx           # mount() — shadow root + data-attributes
      Widget.tsx
      components/        # 12 composants (voir UI-SPEC)
      hooks/
        useChat.ts       # SSE connection, localStorage resume
      styles/
        tokens.css
        widget.css
  inbox/                 # Surface 2 — SPA admin
    package.json
    tsconfig.json
    vite.config.ts       # SPA mode
    index.html
    src/
      main.tsx
      App.tsx
      components/        # 11 composants (voir UI-SPEC)
      hooks/
        useInbox.ts
        useConversation.ts
      styles/
        tokens.css
        inbox.css
```

### Suggested Wave Split

| Vague | Contenu | Durée estimée | Dépendances |
|-------|---------|---------------|-------------|
| Wave 1A | Migration 0005 + `src/models/message.py` | 1 plan | Aucune |
| Wave 1B | `src/routers/chat.py` + `src/agent/streaming.py` + CORS + rate-limit dans `main.py` | 2 plans | Wave 1A |
| Wave 1C | `src/routers/admin_inbox.py` + mise à jour `Conversation.status` + réponse inbox | 1 plan | Wave 1A |
| Wave 2 | `frontend/widget/` complet (main.tsx + composants + useChat.ts) | 2 plans | Wave 1B |
| Wave 3 | `frontend/inbox/` complet + intégration Docker build stage + smoke test | 2 plans | Wave 1C + Wave 2 |

---

## Pattern 1: FastAPI SSE avec StreamingResponse

**Ce que c'est :** L'endpoint `/chat` retourne un `StreamingResponse` dont le contenu est un générateur async qui émet des lignes `data: {json}\n\n`. Le client SSE lit ces lignes comme des server-sent events.

**Format des events SSE (protocole):**

```
# Nœuds classify / retrieve / guardrail
event: status
data: {"type":"status","step":"classify","label":"Analyse en cours…"}

# Tokens LLM depuis draft_node
event: token
data: {"type":"token","delta":"Bonjour"}

# Fin de génération — auto_sent
event: done
data: {"type":"done","auto_sent":true,"confidence":0.92,"citations":[{"title":"Politique de retours","url":"https://example.com/retours"}]}

# Fin de génération — escalated
event: escalated
data: {"type":"escalated"}

# Erreur non-fatale
event: error
data: {"type":"error","message":"Erreur interne"}
```

**Pattern exact pour `src/routers/chat.py`:**

```python
# Source: FastAPI docs + codebase patterns admin_agent.py [VERIFIED: codebase]
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import json
import uuid as _uuid_mod
from uuid import UUID
from typing import AsyncGenerator, Optional

from src.agent.streaming import run_agent_stream
from src.db import async_session_factory
from src.models.conversation import Conversation
from src.models.message import Message

router = APIRouter(prefix="", tags=["chat"])

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[UUID] = None

@router.post("/chat")
async def chat_endpoint(body: ChatRequest, request: Request) -> StreamingResponse:
    conv_id = body.conversation_id or _uuid_mod.uuid4()

    async def event_generator() -> AsyncGenerator[str, None]:
        async with async_session_factory() as session:
            # Créer ou récupérer la conversation
            conv = await session.get(Conversation, conv_id)
            if not conv:
                conv = Conversation(id=conv_id, status="open", channel="widget")
                session.add(conv)
                await session.commit()

            # Persister le message utilisateur
            user_msg = Message(
                conversation_id=conv_id,
                role="user",
                content=body.message,  # PII — jamais loggé
            )
            session.add(user_msg)
            await session.commit()

            # Streamer l'agent
            full_draft = ""
            final_event = None
            async for sse_event in run_agent_stream(body.message, conv_id, session):
                if sse_event["type"] == "token":
                    full_draft += sse_event["delta"]
                if sse_event["type"] in ("done", "escalated"):
                    final_event = sse_event
                yield f"event: {sse_event['type']}\ndata: {json.dumps(sse_event)}\n\n"

            # Persister la réponse assistant après le stream
            if full_draft:
                assistant_msg = Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=full_draft,
                )
                session.add(assistant_msg)
                await session.commit()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # désactive le buffering nginx
        },
    )
```

> Note: `X-Accel-Buffering: no` est critique pour nginx/proxy — sans ça les tokens s'accumulent côté proxy. [ASSUMED — standard practice, non vérifié dans la doc nginx de ce projet]

---

## Pattern 2: LangGraph Streaming avec get_stream_writer

**Problème central :** `litellm.acompletion()` est un appel direct, pas un LangChain `ChatModel`. `astream_events` intercepte les événements LangChain via callbacks — il ne verra pas les tokens litellm directement. Il faudrait wraper litellm dans `ChatLiteLLM` de `langchain_community` — mais ce package n'est pas installé et ajoute une dépendance inutile.

**Solution recommandée :** `get_stream_writer()` de LangGraph 1.2.4 [VERIFIED: import test] dans `draft_node`. Le stream writer est injecté par le runtime LangGraph via contextvars (fonctionne en async Python >= 3.11, le projet est 3.12+ [VERIFIED: pyproject.toml]). Le générateur principal utilise `graph.astream(stream_mode=["values", "custom"])`.

**Pattern pour `src/agent/streaming.py`:**

```python
# Source: langgraph.config.get_stream_writer docstring [VERIFIED: inspect.getsource]
from __future__ import annotations
import json
from collections.abc import AsyncGenerator
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

import src.agent.checkpointer as _checkpointer_mod
from src.agent.graph import build_graph


async def run_agent_stream(
    message: str,
    conversation_id: UUID,
    session: AsyncSession,
) -> AsyncGenerator[dict, None]:
    """Exécute le graphe et yield des dicts d'events SSE.

    Yields:
        {"type": "status", "step": "classify", "label": "..."}
        {"type": "token", "delta": "..."}
        {"type": "done", "auto_sent": True, "confidence": 0.92, "citations": [...]}
        {"type": "escalated"}
        {"type": "error", "message": "..."}
    """
    checkpointer = await _checkpointer_mod.get_checkpointer()
    graph = build_graph(checkpointer, session)
    config = {"configurable": {"thread_id": str(conversation_id)}}

    try:
        async for mode, chunk in graph.astream(
            {"message": message, "conversation_id": conversation_id},
            config=config,
            stream_mode=["values", "custom"],
        ):
            if mode == "custom":
                # Events pushés par get_stream_writer() dans les nœuds
                yield chunk  # chunk = dict d'event SSE
            elif mode == "values":
                # État final après chaque nœud — émettre les events de statut
                # (classify_node, retrieve_node, guardrail_node)
                # Ces statuts sont émis via stream_writer dans chaque nœud
                pass  # handled via custom events
    except Exception as e:
        yield {"type": "error", "message": "Erreur interne"}
```

**Modification de `draft_node` pour streaming de tokens :**

```python
# Ajout dans src/agent/nodes/draft.py
# Source: langgraph.config.get_stream_writer docstring [VERIFIED: inspect.getsource]
from langgraph.config import get_stream_writer

async def draft_node(state: AgentState) -> dict:
    passages = state.get("passages") or []
    if not passages:
        return {"draft": None, "citations": []}

    context_block = "\n\n".join(f'[id:{p["id"]}] {p["text"]}' for p in passages)
    prompt = DRAFT_SYSTEM.format(context_block=context_block)
    stream_writer = get_stream_writer()  # runtime-injected via contextvars

    try:
        response = await acompletion(
            model=settings.DRAFT_MODEL,
            api_base=settings.LITELLM_BASE_URL,
            api_key=settings.LITELLM_MASTER_KEY,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": state["message"]},
            ],
            max_tokens=512,
            temperature=0.1,
            stream=True,
            # NB: stream=True exclut response_format=json_object
            # Draft redevient texte libre, citations parsées en post-traitement
        )

        full_content = []
        async for chunk in response:
            delta = chunk.choices[0].delta.content or ""
            if delta:
                full_content.append(delta)
                stream_writer({"type": "token", "delta": delta})

        # Parse JSON du contenu complet (draft_node retourne toujours JSON)
        import json as _json
        try:
            data = _json.loads("".join(full_content))
            return {
                "draft": data.get("draft"),
                "citations": data.get("citations") or [],
            }
        except _json.JSONDecodeError:
            # Fallback : contenu brut comme draft, pas de citations
            return {"draft": "".join(full_content), "citations": []}

    except Exception:
        logger.exception("draft_node streaming: erreur — draft=None")
        return {"draft": None, "citations": []}
```

> **Alerte JSON + stream=True :** `response_format={"type": "json_object"}` est incompatible avec `stream=True` dans certains modèles (OpenAI retourne une erreur 400). La solution : laisser le modèle générer du JSON en texte libre (le system prompt reste le même), puis parser le JSON concaténé une fois le stream terminé. Le `stream_writer` émet les tokens bruts (JSON partiel inclus). Le widget doit donc accumuler les tokens et afficher le texte brut pendant le streaming — l'affichage structuré (citations) n'est disponible qu'à l'event `done`. [ASSUMED — comportement OpenAI, non testé avec litellm proxy]

**Alternative si JSON + stream pose problème :** Changer le prompt pour que `draft` soit du texte pur et `citations` soient extraites séparément (non-streaming). Recommandé pour v1. Pour v0, accumuler et parser est suffisant.

**Events de statut depuis classify/retrieve/guardrail_node :**

```python
# Pattern à ajouter dans chaque nœud concerné
# Source: get_stream_writer docstring pattern [VERIFIED: inspect.getsource]
from langgraph.config import get_stream_writer

async def classify_node(state: AgentState) -> dict:
    stream_writer = get_stream_writer()
    stream_writer({"type": "status", "step": "classify", "label": "Analyse en cours…"})
    # ... reste identique
```

---

## Pattern 3: Rate-limiting avec Slowapi + Redis

**Choix :** slowapi 0.1.9 (déjà installé [VERIFIED: pip show]) avec Redis comme storage backend. Évite une implémentation maison, s'intègre à FastAPI en 3 lignes. Redis est déjà dans la stack (Arq). [VERIFIED: pyproject.toml]

**Limites recommandées pour `/chat` :**
- Par IP : 20 requêtes/minute (protection flood)
- Par conversation_id : 10 requêtes/minute (protection abuse d'une conversation)

```python
# Source: slowapi README + import tests [VERIFIED: slowapi ok]
# Dans src/main.py
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=str(settings.REDIS_URL),  # Redis existant
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Dans src/routers/chat.py
from slowapi import Limiter
from slowapi.util import get_remote_address

@router.post("/chat")
@limiter.limit("20/minute")  # par IP
async def chat_endpoint(body: ChatRequest, request: Request) -> StreamingResponse:
    ...
```

> `request: Request` est requis par slowapi même si non utilisé directement dans le handler. [VERIFIED: slowapi source]

**CORS allowlist dans `main.py` :**

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CHAT_CORS_ORIGINS,  # list[str] depuis .env
    allow_credentials=False,  # pas de cookies sur endpoint public
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)
```

**Nouveaux champs dans `Settings` :**

```python
# src/config.py — ajouts Phase 5
CHAT_CORS_ORIGINS: list[str] = ["*"]  # override en prod avec liste d'origines
CHAT_RATE_LIMIT: str = "20/minute"    # slowapi format
WIDGET_STATIC_DIR: str = "frontend/widget/dist"
INBOX_STATIC_DIR: str = "frontend/inbox/dist"
```

---

## Pattern 4: Migration 0005 — Table messages

**Schéma recommandé :**

```python
# alembic/versions/0005_messages.py
# Source: pattern 0004_conversations.py [VERIFIED: codebase]
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"

def upgrade() -> None:
    op.create_table(
        "messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "role",
            sa.String(20),
            nullable=False,
        ),  # ∈ {user, assistant, human}
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    # Index pour lecture triée par conversation (inbox + widget resume)
    op.create_index(
        "ix_messages_conversation_created",
        "messages",
        ["conversation_id", "created_at"],
    )

def downgrade() -> None:
    op.drop_index("ix_messages_conversation_created", table_name="messages")
    op.drop_table("messages")
```

**Modèle SQLAlchemy (`src/models/message.py`) :**

```python
from __future__ import annotations
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base

class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
```

**Mise à jour `Conversation.status` :** Ajouter `resolved` comme valeur valide. Le statut `resolved` est set par `POST /admin/inbox/{id}/reply`. La contrainte est documentaire (pas de CHECK constraint DB en v0 — cohérent avec 0004). [VERIFIED: 0004_conversations.py — pas de CHECK constraint]

**Historique en v0 : stateless par message.** Le contexte agent reçoit seulement le message courant (pas l'historique des tours précédents). Les messages sont persistés dans la table `messages` pour l'inbox humaine. Passer l'historique au state LangGraph = v1 (multi-tour). [Décision cohérente avec CONTEXT.md Claude's Discretion]

---

## Pattern 5: Vite Library Build — Widget IIFE + Shadow DOM

**`frontend/widget/vite.config.ts` :**

```typescript
// Source: Vite docs library mode [ASSUMED — standard Vite pattern, non testé ici]
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    lib: {
      entry: "src/main.tsx",
      name: "ZolvWidget",
      fileName: "widget",
      formats: ["iife"],
    },
    rollupOptions: {
      // React inliné dans le bundle — pas de dépendances externes
      // (le bundle est self-contained pour l'embed tiers)
      external: [],
      output: {
        inlineDynamicImports: true,
      },
    },
    // CSS séparée par défaut — le ?inline trick gère ça
    cssCodeSplit: false,
  },
});
```

**Injection CSS dans Shadow DOM (`src/main.tsx`) :**

```typescript
// Source: Vite docs ?inline query [ASSUMED — standard Vite pattern]
import widgetStyles from "./styles/widget.css?inline";
import tokensStyles from "./styles/tokens.css?inline";

function mount() {
  const script = document.currentScript as HTMLScriptElement;
  const apiBase = script.dataset.api ?? "";
  const accent = script.dataset.accent ?? "#2563EB";
  const accentFg = script.dataset.accentFg ?? "#FFFFFF";
  const title = script.dataset.title ?? "Support";
  const position = (script.dataset.position ?? "bottom-right") as "bottom-right" | "bottom-left";

  const host = document.createElement("div");
  host.id = "zolv-widget-host";
  document.body.appendChild(host);

  const shadow = host.attachShadow({ mode: "open" });

  // Injecter CSS dans le shadow root
  const style = document.createElement("style");
  style.textContent = `
    :host { --z-accent: ${accent}; --z-accent-fg: ${accentFg}; }
    ${tokensStyles}
    ${widgetStyles}
  `;
  shadow.appendChild(style);

  // Mount React dans le shadow root
  const mountPoint = document.createElement("div");
  shadow.appendChild(mountPoint);

  import("react-dom/client").then(({ createRoot }) => {
    const root = createRoot(mountPoint);
    root.render(
      <Widget apiBase={apiBase} title={title} position={position} />
    );
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mount);
} else {
  mount();
}
```

> **Piège Shadow DOM + React :** React 18 attache les event listeners à `document` par défaut. Dans un Shadow DOM, les events synthétiques peuvent ne pas remonter à `document`. Solution : passer le `shadow` root comme container React via `createRoot(mountPoint)` — React 18 attache les listeners au container, pas au document. Ce pattern est correct. [ASSUMED — comportement React 18 Shadow DOM, non testé ici]

**`frontend/inbox/vite.config.ts` (SPA standard) :**

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "dist",
    // SPA — pas de lib mode
  },
  base: "/admin-inbox/",  // servi sous ce préfixe par FastAPI
});
```

**Serving des assets par FastAPI :**

```python
# src/main.py — ajout Phase 5
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Widget IIFE — servi à /widget.js
app.mount("/widget", StaticFiles(directory=settings.WIDGET_STATIC_DIR), name="widget")

# Inbox SPA — servi sous /admin-inbox/
app.mount(
    "/admin-inbox",
    StaticFiles(directory=settings.INBOX_STATIC_DIR, html=True),
    name="inbox",
)
```

> `StaticFiles(html=True)` active la fallback vers `index.html` pour les routes SPA. [VERIFIED: FastAPI docs pattern]

---

## Pattern 6: Admin Inbox Endpoints

```python
# src/routers/admin_inbox.py
# Source: pattern admin_agent.py [VERIFIED: codebase]
from fastapi import APIRouter, Depends
from sqlalchemy import select
from src.routers.admin_auth import require_admin_key
from src.db import async_session_factory
from src.models.conversation import Conversation
from src.models.message import Message

router = APIRouter(
    prefix="/admin",
    tags=["inbox"],
    dependencies=[Depends(require_admin_key)],
)

@router.get("/inbox")
async def list_escalated() -> list[dict]:
    """Liste les conversations escaladées (status=escalated)."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(Conversation)
            .where(Conversation.status == "escalated")
            .order_by(Conversation.updated_at.desc())
        )
        convs = result.scalars().all()
        return [{"id": str(c.id), "status": c.status, "created_at": c.created_at.isoformat()} for c in convs]

@router.get("/inbox/{conversation_id}")
async def get_conversation_detail(conversation_id: UUID) -> dict:
    """Retourne historique complet + brouillon + confiance."""
    async with async_session_factory() as session:
        conv = await session.get(Conversation, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        msgs_result = await session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        messages = [
            {"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()}
            for m in msgs_result.scalars().all()
        ]
        return {
            "id": str(conv.id),
            "status": conv.status,
            "draft": conv.draft,
            "messages": messages,
        }

class ReplyRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)

@router.post("/inbox/{conversation_id}/reply")
async def send_reply(conversation_id: UUID, body: ReplyRequest) -> dict:
    """Envoie la réponse humaine et clôt la conversation (status=resolved)."""
    async with async_session_factory() as session:
        conv = await session.get(Conversation, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        # Persister le message humain
        msg = Message(conversation_id=conversation_id, role="human", content=body.content)
        session.add(msg)
        # Clôturer la conversation
        await session.execute(
            sqlalchemy.update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(status="resolved")
        )
        await session.commit()
        return {"status": "resolved"}
```

---

## Pattern 7: useChat Hook — SSE côté widget

```typescript
// frontend/widget/src/hooks/useChat.ts
// Source: EventSource / fetch SSE pattern [ASSUMED — standard browser API]
const STORAGE_KEY = "zolv_conv_id";

export function useChat(apiBase: string) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [status, setStatus] = useState<"idle" | "streaming" | "escalated" | "error">("idle");
  const [streamingLabel, setStreamingLabel] = useState<string>("");
  const convIdRef = useRef<string>(localStorage.getItem(STORAGE_KEY) ?? "");

  async function sendMessage(text: string) {
    setStatus("streaming");
    setMessages(prev => [...prev, { role: "user", content: text }]);
    let assistantContent = "";

    const res = await fetch(`${apiBase}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, conversation_id: convIdRef.current || undefined }),
    });

    if (!res.ok || !res.body) {
      setStatus("error");
      return;
    }

    // SSE via fetch ReadableStream (pas EventSource — nécessite GET)
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() ?? "";
      for (const block of lines) {
        const dataLine = block.split("\n").find(l => l.startsWith("data:"));
        if (!dataLine) continue;
        const event = JSON.parse(dataLine.slice(5).trim());

        if (event.type === "status") {
          setStreamingLabel(event.label);
        } else if (event.type === "token") {
          assistantContent += event.delta;
          setMessages(prev => {
            const last = prev[prev.length - 1];
            if (last?.role === "assistant") {
              return [...prev.slice(0, -1), { ...last, content: assistantContent }];
            }
            return [...prev, { role: "assistant", content: assistantContent }];
          });
        } else if (event.type === "done") {
          localStorage.setItem(STORAGE_KEY, event.conversation_id ?? convIdRef.current);
          setStatus("idle");
        } else if (event.type === "escalated") {
          setStatus("escalated");
        } else if (event.type === "error") {
          setStatus("error");
        }
      }
    }
  }

  return { messages, status, streamingLabel, sendMessage };
}
```

> **fetch vs EventSource pour SSE :** EventSource ne supporte que GET. Notre endpoint est POST. Utiliser `fetch` avec `ReadableStream` est la solution standard pour SSE sur POST. [ASSUMED — comportement browser standard]

---

## Don't Hand-Roll

| Problème | Ne pas construire | Utiliser à la place | Pourquoi |
|----------|------------------|---------------------|---------|
| Rate-limiting FastAPI | Token bucket maison sur Redis | slowapi 0.1.9 (déjà installé) | Gère IP extraction, headers 429, sliding window |
| CORS | Middleware custom | `CORSMiddleware` FastAPI | Preflight OPTIONS, vary headers, credentials |
| SSE parsing côté widget | Parser texte/event custom | Pattern ReadableStream standard (15 lignes — voir useChat.ts) | Suffisant, pas de lib nécessaire |
| Serving SPA / static | FileResponse manuel par route | `StaticFiles(html=True)` | SPA fallback intégré |
| CSS shadow DOM injection | Build pipeline custom | `?inline` import Vite | Natif Vite 5 |
| UUID4 conversation_id | ID séquentiel / hash | `uuid.uuid4()` | 122 bits d'entropie = IDOR impossible |

---

## Common Pitfalls

### Pitfall 1: `response_format=json_object` incompatible avec `stream=True`

**Ce qui se passe :** litellm (et OpenAI) retourne une erreur 400 si `response_format={"type":"json_object"}` est passé avec `stream=True`.
**Pourquoi :** JSON mode force une réponse complète structurée — incompatible avec le streaming.
**Mitigation :** Retirer `response_format` du call streaming. Le system prompt demande déjà du JSON — accumuler les tokens et parser à la fin. Valider avec `try/except json.JSONDecodeError`.
**Warning sign :** `litellm.BadRequestError` ou `400 Bad Request` dans les logs du streaming path.

### Pitfall 2: Nginx / proxy bufferise le SSE

**Ce qui se passe :** Le reverse proxy accumule les chunks avant de les envoyer au client, détruisant l'effet streaming.
**Mitigation :** Header `X-Accel-Buffering: no` dans la StreamingResponse + `proxy_buffering off` dans la config nginx si applicable.
**Warning sign :** Les tokens arrivent tous d'un coup avec 5-10s de délai.

### Pitfall 3: `get_stream_writer()` retourne un no-op hors du contexte graph

**Ce qui se passe :** Si `draft_node` est appelé directement (tests unitaires sans graph), `get_stream_writer()` retourne un writer no-op. Le node doit fonctionner sans stream writer actif.
**Mitigation :** Le comportement no-op est géré par LangGraph — pas de try/except nécessaire, mais les tests unitaires du `draft_node` ne verront pas les tokens émis.
**Warning sign :** Tests unitaires draft_node passent mais stream_writer ne reçoit rien — c'est attendu.

### Pitfall 4: Vite library mode inline React (taille bundle)

**Ce qui se passe :** React + ReactDOM inlinés dans l'IIFE font ~150KB gzipped. Acceptable pour un widget d'embed self-hosted.
**Alternative non recommandée :** Externaliser React via `external: ['react', 'react-dom']` — la page hôte devrait fournir React, impossible à garantir.
**Décision :** Inline tout dans le bundle IIFE. La souveraineté prime sur la taille.

### Pitfall 5: `document.currentScript` dans un module ES

**Ce qui se passe :** `document.currentScript` est `null` dans un module ES (`type="module"`). Vite IIFE utilise `(function(){ ... })()` — `currentScript` est disponible au moment de l'exécution synchrone de l'IIFE.
**Mitigation :** Lire `document.currentScript` en haut du IIFE, avant tout `await` ou dynamic import. Stocker dans une variable closure.
**Warning sign :** `script.dataset.api` est `undefined` à runtime.

### Pitfall 6: Session SQLAlchemy non fermée en cas d'erreur SSE mid-stream

**Ce qui se passe :** Si le client coupe la connexion pendant le streaming, le générateur async est cancelled mais la session peut rester ouverte.
**Mitigation :** Utiliser `async with async_session_factory() as session:` à l'intérieur du générateur (pattern context manager) — la session est close à la sortie du `with`, même en cas de `GeneratorExit`.
**Warning sign :** `asyncpg: connection pool exhausted` en charge.

### Pitfall 7: CORS preflight échoue pour le widget sur une origine différente

**Ce qui se passe :** Le browser envoie un `OPTIONS /chat` avant le `POST`. Si le router ne répond pas correctement (ou si CORS n'est pas configuré avant le router), la requête échoue silencieusement.
**Mitigation :** `app.add_middleware(CORSMiddleware, ...)` doit être appelé avant `app.include_router(chat_router)` dans `main.py`. L'ordre des middlewares FastAPI est LIFO (last in, first out pour les requêtes entrantes) — ajouter CORS en dernier = traité en premier.
**Warning sign :** `CORS error` dans la console du navigateur.

### Pitfall 8: `get_stream_writer` + Python < 3.11 (non applicable ici)

**Status :** Non applicable — projet Python 3.12+. Documenté pour mémoire si downgrade jamais envisagé.

---

## Streaming Architecture Decision — Justification

**Option A (recommandée) : `graph.astream(stream_mode=["values", "custom"])` + `get_stream_writer()`**
- Conserve le checkpointer Postgres actif
- Persiste l'état LangGraph normalement (AGENT-04 maintenu)
- Un seul code path (pas de duplication classify/retrieve/guardrail)
- `get_stream_writer()` disponible en LangGraph 1.2.4 [VERIFIED: import test]
- Python 3.12+ requis pour contextvar propagation async [VERIFIED: pyproject.toml]

**Option B rejetée : bypass graph pour le draft, ainvoke pour le reste**
- Nécessite d'exécuter le graph deux fois (une fois jusqu'à guardrail, une fois pour le draft)
- LangGraph 1.2.4 ne supporte pas l'interruption mid-graph sans HITL
- Perd la persistence checkpointer sur le draft state

**Option C rejetée : `astream_events` v2**
- Intercepte les events LangChain via callbacks
- `litellm.acompletion()` n'est pas un LangChain `ChatModel` — ses tokens ne remontent pas
- Nécessiterait `langchain_community.ChatLiteLLM` — dépendance non installée

---

## Historique conversations — v0 stateless

**Décision v0 :** L'agent reçoit uniquement le message courant, pas l'historique des tours. La table `messages` stocke l'historique pour l'inbox humaine et la reprise visuelle côté widget. Le contexte multi-tour (passer les messages précédents au LangGraph state) est reporté à v1. [CONTEXT.md Claude's Discretion]

**Implication :** `run_agent_stream(message, conv_id, session)` ne lit pas la table `messages` — il passe juste `{"message": message, "conversation_id": conv_id}` au graph. Le LangGraph checkpointer maintient l'état interne du graphe entre les appels pour une même conversation mais le `draft_node` ne voit pas l'historique des messages.

---

## Docker Build Integration

**Stratégie : build frontend en CI / au démarrage, pas dans l'image finale.**

Option recommandée pour v0 : **build stage séparé dans Dockerfile.**

```dockerfile
# Stage 1: build frontend (ajout au Dockerfile existant)
FROM node:22-alpine AS frontend-builder

WORKDIR /app/frontend

# Widget
COPY frontend/widget/package*.json frontend/widget/
RUN cd frontend/widget && npm ci
COPY frontend/widget/ frontend/widget/
RUN cd frontend/widget && npm run build

# Inbox
COPY frontend/inbox/package*.json frontend/inbox/
RUN cd frontend/inbox && npm ci
COPY frontend/inbox/ frontend/inbox/
RUN cd frontend/inbox && npm run build

# Stage final — copier les dist dans l'image api
# Dans le stage final existant (python:3.12-slim), ajouter:
COPY --from=frontend-builder /app/frontend/widget/dist ./frontend/widget/dist
COPY --from=frontend-builder /app/frontend/inbox/dist ./frontend/inbox/dist
```

> `node:22-alpine` car Node 22.19.0 est installé localement [VERIFIED: node --version]. Alpine image pour minimisr la taille.

**Volume alternatif pour dev :** Monter `frontend/widget/dist` comme volume dans le service `api` — permet de rebuilder le widget sans rebuilder le container Python. [ASSUMED — pattern docker compose volumes]

---

## Security Domain (ASVS L1)

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | Partiel — endpoint `/chat` est public, `/admin/inbox` nécessite X-Admin-Key | `require_admin_key` existant (réutilisé) |
| V3 Session Management | Non — pas de session cookie, conversation_id UUID4 | UUID4 128-bit entropy |
| V4 Access Control | Oui — IDOR conversation_id | UUID4 server-issued (non devinable) |
| V5 Input Validation | Oui — message DoS bounds | `Field(..., max_length=2000)` pattern existant |
| V6 Cryptography | Non — pas de crypto nouvelle | Pas de nouvelle crypto |

### Threat Model pour `/chat`

| Threat | STRIDE | Mitigation |
|--------|--------|------------|
| Flood de requêtes /chat | Denial of Service | slowapi 20/min par IP + 2000 chars max |
| Prompt injection via message client | Tampering | Role separation existant (draft_node): message dans role `user`, jamais dans system |
| Prompt injection via contenu KB | Tampering | context_block via passages contrôlés (existing GUARD-01) |
| IDOR: lire une conversation d'un autre | Information Disclosure | UUID4 128-bit (2^122 combinaisons — non devinable), pas d'endpoint d'énumération |
| XSS via réponse LLM dans widget | Tampering | React JSX text nodes HTML-escapés automatiquement. NEVER `dangerouslySetInnerHTML`. |
| XSS via citation URL | Tampering | Valider `source_url` = schéma `http://` ou `https://` avant rendu `<a href>` |
| PII dans logs (message client) | Information Disclosure | Body.message jamais loggé — pattern établi admin_agent.py |
| Abuse de conversation_id (replay) | Repudiation | Rate-limit par conversation_id (10/min) en plus du rate-limit IP |
| CORS bypass | Elevation of Privilege | `allow_origins=settings.CHAT_CORS_ORIGINS` — liste explicite en prod |

**Vérification citation URL (à implémenter dans l'inbox ET le widget) :**

```python
# src/routers/chat.py — helper avant sérialisation citations
def safe_citation_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None  # drop les URLs non-HTTP (javascript:, data:, etc.)
    return url
```

```typescript
// frontend/widget/src/components/CitationChip.tsx
function safeUrl(url: string | undefined): string | undefined {
  if (!url) return undefined;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? url : undefined;
  } catch {
    return undefined;
  }
}
```

---

## Don't Hand-Roll (récapitulatif)

| Problème | Ne pas construire | Utiliser |
|----------|-------------------|---------|
| Rate limiting | Token bucket Redis maison | slowapi 0.1.9 |
| CORS | Middleware custom | CORSMiddleware FastAPI |
| SSE serving | Chunked encoding manuel | StreamingResponse FastAPI |
| SPA fallback | Route catch-all manuel | StaticFiles(html=True) |
| CSS Shadow DOM | Build pipeline custom | Vite `?inline` import |
| UUID génération | ID séquentiel / hash custom | uuid.uuid4() |
| Tokens from LLM in graph | Bypass graph | `get_stream_writer()` LangGraph |

---

## Validation Architecture

> `nyquist_validation` non explicitement désactivé dans .planning/config.json (non trouvé) → section incluse.

### Test Framework

| Property | Value |
|----------|-------|
| Framework Python | pytest 8.x + pytest-asyncio 0.24 + pytest-httpx 0.36.2 |
| Framework JS | Pas de tests JS en v0 — build smoke uniquement |
| Config file | `pyproject.toml` [tool.pytest.ini_options] |
| Quick run (Python) | `pytest tests/test_router_chat.py tests/test_router_admin_inbox.py -x` |
| Full suite | `pytest --cov=src --cov-report=term-missing` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | Fichier |
|--------|----------|-----------|-------------------|---------|
| CHAN-03 | POST /chat sans rate-limit → 200 SSE stream | integration | `pytest tests/test_router_chat.py::test_chat_happy_path_sse -x` | Wave 0 gap |
| CHAN-03 | POST /chat message trop long → 422 | unit | `pytest tests/test_router_chat.py::test_chat_message_too_long -x` | Wave 0 gap |
| CHAN-03 | POST /chat sans conversation_id → server génère UUID | unit | `pytest tests/test_router_chat.py::test_chat_creates_conversation -x` | Wave 0 gap |
| CHAN-02 | SSE stream contient events token + done | integration | `pytest tests/test_router_chat.py::test_chat_sse_event_sequence -x` | Wave 0 gap |
| CHAN-02 | run_agent_stream yields token events | unit | `pytest tests/agent/test_streaming.py::test_stream_yields_tokens -x` | Wave 0 gap |
| CHAN-03 | Rate-limit déclenche 429 après N requêtes | integration | `pytest tests/test_router_chat.py::test_chat_rate_limit -x` | Wave 0 gap |
| HAND-01 | GET /admin/inbox → liste conversations escaladées | integration | `pytest tests/test_router_admin_inbox.py::test_list_escalated -x` | Wave 0 gap |
| HAND-01 | GET /admin/inbox sans clé → 401 | unit | `pytest tests/test_router_admin_inbox.py::test_inbox_requires_key -x` | Wave 0 gap |
| HAND-02 | GET /admin/inbox/{id} → historique + draft + confiance | integration | `pytest tests/test_router_admin_inbox.py::test_get_detail -x` | Wave 0 gap |
| HAND-02 | POST /admin/inbox/{id}/reply → status=resolved + message human | integration | `pytest tests/test_router_admin_inbox.py::test_reply_resolves -x` | Wave 0 gap |
| Migration | 0005 messages table created + index | integration | `pytest tests/test_migrations.py -k 0005 -x` | Wave 0 gap |

### Sampling Rate

- **Par task commit :** `pytest tests/test_router_chat.py tests/test_router_admin_inbox.py -x`
- **Par wave merge :** `pytest --cov=src --cov-report=term-missing`
- **Phase gate :** Full suite vert avant `/gsd-verify-work`, coverage >= 80%

### Wave 0 Gaps

- [ ] `tests/test_router_chat.py` — 6 tests CHAN-02/CHAN-03
- [ ] `tests/agent/test_streaming.py` — 3 tests run_agent_stream
- [ ] `tests/test_router_admin_inbox.py` — 5 tests HAND-01/HAND-02

### Pattern test SSE avec httpx AsyncClient

```python
# Source: httpx.Response.aiter_lines [VERIFIED: hasattr test]
@pytest.mark.asyncio
async def test_chat_sse_event_sequence(async_client, admin_key, monkeypatch):
    """SSE stream contient au moins un event token et un event done."""
    # Mock run_agent_stream pour éviter appel LLM
    async def mock_stream(*args, **kwargs):
        yield {"type": "status", "step": "classify", "label": "Analyse…"}
        yield {"type": "token", "delta": "Bonjour"}
        yield {"type": "done", "auto_sent": True, "confidence": 0.92, "citations": []}

    monkeypatch.setattr("src.routers.chat.run_agent_stream", mock_stream)

    async with async_client.stream(
        "POST", "/chat",
        json={"message": "Quel est le délai de retour ?"},
    ) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        events = []
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:].strip()))

    types = [e["type"] for e in events]
    assert "token" in types
    assert "done" in types
```

> `async_client.stream()` (httpx context manager) est requis pour le streaming — `async_client.post()` attend la réponse complète. [VERIFIED: httpx docs + aiter_lines available]

---

## Environment Availability

| Dépendance | Requise par | Disponible | Version | Fallback |
|------------|------------|-----------|---------|---------|
| Node.js | Build frontend widget + inbox | ✓ | 22.19.0 | — |
| npm | Package install frontend | ✓ | 10.9.3 | — |
| slowapi | Rate-limiting /chat | ✓ | 0.1.9 | Implémentation Redis maison (non recommandée) |
| litellm acompletion stream=True | Token streaming | ✓ | 1.88.1 | — |
| langgraph get_stream_writer | Token push depuis nœud | ✓ | 1.2.4 | — |
| httpx aiter_lines | Tests SSE | ✓ | 0.28.1 | — |
| pytest-httpx IteratorStream | Mock LLM stream | ✓ | 0.36.2 | — |
| FastAPI StaticFiles | Serving widget/inbox | ✓ | 0.136.3 | — |
| Redis (Arq) | Storage slowapi | ✓ (en compose) | 7-alpine | Limiter sans storage (in-memory, non distribué) |

**Aucune dépendance bloquante sans fallback.**

---

## Open Questions

1. **JSON mode + stream=True : comportement exact avec le litellm proxy local**
   - Ce qu'on sait : OpenAI API rejette `response_format=json` + `stream=True` avec 400. LiteLLM proxy peut avoir un comportement différent selon le modèle routé.
   - Ce qui est flou : si le proxy litellm intercepte et gère cette combinaison, ou s'il passe tel quel au modèle.
   - Recommandation : retirer `response_format` du call streaming, parser le JSON accumulé. Tester en dev avec le proxy réel avant de commiter.

2. **Conversation_id dans la réponse SSE pour localStorage**
   - Ce qu'on sait : le `conversation_id` est créé par le serveur si absent du body.
   - Ce qui est flou : l'event `done` doit inclure `conversation_id` pour que le widget le stocke en localStorage.
   - Recommandation : ajouter `"conversation_id": str(conv_id)` à l'event `done`.

3. **Concurrent SSE streams sur la même conversation**
   - Ce qu'on sait : `conversation_id` peut être réutilisé (localStorage). Si l'utilisateur ouvre deux onglets, deux streams peuvent modifier la même conversation.
   - Ce qui est flou : LangGraph checkpointer gère-t-il les écritures concurrentes sur le même thread_id ?
   - Recommandation : accepter le risque pour v0 (même conversation ≈ même device ≈ même utilisateur). Ajouter `UNIQUE` constraint sur `(conversation_id, created_at)` si problème détecté.

4. **Taille bundle IIFE widget**
   - Ce qu'on sait : React 18 + ReactDOM inline = ~150KB gzipped estimé.
   - Recommandation : mesurer après le premier build, documenter dans un commentaire `vite.config.ts`. Si > 250KB gzipped, investiguer tree-shaking.

---

## Assumptions Log

| # | Claim | Section | Risque si faux |
|---|-------|---------|----------------|
| A1 | `response_format=json_object` incompatible avec `stream=True` dans litellm 1.88.1 + proxy | Pattern 2 — draft_node streaming | draft_node streaming pourrait fonctionner avec json mode, mais plus complexe à tester. Fallback: retirer response_format reste correct. |
| A2 | `document.currentScript` disponible dans l'IIFE Vite au moment d'exécution | Pattern 5 — widget main.tsx | Sinon : lire les data-attributes via querySelector sur le script tag. Workaround possible. |
| A3 | React 18 attache les event listeners au container createRoot, pas au document | Pattern 5 — Shadow DOM | Sinon : events click dans le shadow root ne déclenchent pas les handlers React. Workaround: passer le shadow root comme event dispatcher. |
| A4 | `X-Accel-Buffering: no` header résout le buffering nginx | Pattern 1 — StreamingResponse | Sans nginx dans la stack actuelle (compose expose port 8000 direct), non applicable immédiatement. |
| A5 | Bundle IIFE React inline ~ 150KB gzipped | Pattern 4 — Docker build | Si > 250KB, impact perf embed. Mesurer après premier build. |

---

## State of the Art

| Old Approach | Current Approach | Since | Impact |
|--------------|------------------|-------|--------|
| EventSource (GET) pour SSE | `fetch` ReadableStream (POST SSE) | Toujours nécessaire pour POST | Évite une réécriture d'endpoint en GET |
| astream_events v1 | astream_events v2 / v3 + `get_stream_writer` | LangGraph 0.2+ | Token streaming sans LangChain ChatModel wrapper |
| `response_format=json` | Format JSON textuel + parse post-stream | Compatible stream=True | Simplifie le streaming |
| Class component React | Function components + hooks | React 16.8+ | Toute la codebase widget doit utiliser les hooks |

---

## Sources

### Primary (HIGH confidence)
- [VERIFIED: pyproject.toml] — versions des dépendances Python
- [VERIFIED: pip show slowapi / litellm / langgraph] — présence et versions dans l'environnement
- [VERIFIED: npm registry] — vite@5.4.21, react@18.3.1, @vitejs/plugin-react@4.7.0, typescript@5.9.3
- [VERIFIED: inspect.getsource langgraph.config.get_stream_writer] — API et docstring complète
- [VERIFIED: inspect.getsource CompiledStateGraph.astream_events] — signature version v1/v2/v3
- [VERIFIED: import test] — slowapi Limiter, RedisStorage, FastAPI StreamingResponse, CORSMiddleware, StaticFiles
- [VERIFIED: httpx.Response] — aiter_lines, aiter_bytes disponibles
- [VERIFIED: pytest_httpx] — IteratorStream disponible
- [VERIFIED: codebase] — admin_agent.py, admin_auth.py, draft.py, graph.py, runner.py, conftest.py, 0004_conversations.py, 05-CONTEXT.md, 05-UI-SPEC.md

### Secondary (MEDIUM confidence)
- Vite library mode IIFE + CSS ?inline : pattern standard documenté dans Vite 5 docs [ASSUMED]
- React 18 event delegation dans Shadow DOM : comportement connu [ASSUMED]
- `document.currentScript` dans IIFE synchrone : comportement standard [ASSUMED]

---

## Metadata

**Confidence breakdown:**
- Standard Stack Python : HIGH — tout vérifié via pip/import
- Standard Stack JS : HIGH — versions vérifiées npm registry
- Architecture patterns : HIGH — basé sur le codebase existant + imports vérifiés
- SSE / LangGraph streaming : HIGH — API vérifiée via inspect, pattern get_stream_writer documenté
- Widget Shadow DOM CSS : MEDIUM — Vite ?inline est standard mais non testé ici
- React Shadow DOM events : MEDIUM — comportement connu React 18 mais non testé ici

**Research date:** 2026-06-11
**Valid until:** 2026-07-11 (dépendances stables, LangGraph 1.x dans la même série)
