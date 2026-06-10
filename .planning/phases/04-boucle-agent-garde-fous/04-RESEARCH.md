# Phase 04: Boucle agent + garde-fous — Research

**Researched:** 2026-06-11
**Domain:** LangGraph agent loop, LiteLLM structured output, deterministic guardrails, Postgres persistence
**Confidence:** HIGH (stack verified against PyPI registry + official docs)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **GA1 — Graphe & état**: 5 nœuds exacts `classify → retrieve → draft → guardrail → decide`. Persistance via `langgraph-checkpoint-postgres` (AsyncPostgresSaver) sur la **même** Postgres. State = TypedDict. Table `conversations` (migration 0004) ; son `id` = thread_id LangGraph.
- **GA2 — Classification**: LLM petit modèle via LiteLLM, sortie structurée JSON. Taxonomie `kb_question, order_status, return, smalltalk, other`. `smalltalk` court-circuite le retrieval. Alias LiteLLM config, pas en dur.
- **GA3 — Garde-fous in-graph déterministes** (NeMo DIFFÉRÉ). GUARD-01 = prompt contraint + escalade si aucun passage pertinent. GUARD-02 = citation obligatoire sinon confiance basse. GUARD-03 = confiance hybride dérivée des scores rerank des passages cités.
- **GA4 — Décision**: auto-send si `confidence >= settings.CONFIDENCE_THRESHOLD (0.85)` sinon escalade. Escalade v0 = `conversation.status=escalated` + persist draft + log structuré. Surface = `run_agent(...)` + `POST /admin/agent` (X-Admin-Key).

### Claude's Discretion

- Découpage interne `src/agent/` (graph, nodes, state, guardrails).
- Prompts exacts (classify, draft), format des citations dans la réponse.
- Seuil de pertinence "hors-contexte" (floor sur score rerank top passage).
- Formule exacte confiance hybride (mapping scores rerank → [0,1]).
- Aliases LiteLLM concrets (modèle classify vs draft) — BYO clé, config.json/env.

### Deferred Ideas (OUT OF SCOPE)

- NeMo Guardrails (Colang runtime)
- Inbox humain réel + notification d'escalade (Phase 5)
- Streaming SSE/WebSocket (Phase 5)
- Spans OTel/Laminar complets + éval RAGAS (Phase 6)
- Cache réponses / optimisation coût
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| AGENT-01 | L'agent classifie l'intention du message entrant | LiteLLM acompletion + response_format JSON, nœud classify |
| AGENT-02 | Boucle LangGraph classify→retrieve→draft→guardrail→decide | StateGraph 1.2.4 API, add_conditional_edges pour routing smalltalk |
| AGENT-03 | Auto-send si confiance >= 0.85, sinon escalade | Nœud decide + settings.CONFIDENCE_THRESHOLD + update conversations |
| AGENT-04 | État du graphe persiste en Postgres | AsyncPostgresSaver 3.1.0 + psycopg 3.3.4 + pool dédié |
| GUARD-01 | Répond uniquement depuis le contexte récupéré | Prompt systémique contraint + floor de pertinence sur top passage |
| GUARD-02 | Chaque réponse inclut une citation vers sa source | Validation déterministe des citation_ids dans le draft |
| GUARD-03 | Chaque réponse porte un score de confiance | Formule sigmoid sur scores rerank des passages cités |
</phase_requirements>

---

## Summary

Phase 4 ajoute la boucle agent LangGraph complète par-dessus le pipeline RAG existant (Phase 3). Le graphe orchestre 5 nœuds : classify (LiteLLM JSON), retrieve (pipeline.py existant), draft (LiteLLM prompt contraint), guardrail (checks déterministes), decide (seuil 0.85 / escalade). L'état persiste via `langgraph-checkpoint-postgres` (AsyncPostgresSaver) qui utilise **psycopg 3** — un driver **distinct** d'asyncpg utilisé par SQLAlchemy. Les deux coexistent sans conflit sur la même base Postgres en utilisant des pools séparés.

Le principal risque d'implémentation est la **dualité de drivers** (asyncpg pour SQLAlchemy, psycopg pour LangGraph) : les deux pools sont indépendants, `checkpointer.setup()` crée ses propres tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`) sans passer par Alembic, et ce comportement est intentionnel et sans danger. Le second risque est la **normalisation des scores rerank** : les scores bruts du cross-encoder bge-reranker-v2-m3 sont des logits non bornés (exemples observés : -8.19 à +5.26) ; la transformation sigmoid est la normalisation standard pour les ramener à [0,1].

**Primary recommendation:** Une pool psycopg dédiée au checkpointer (créée au startup FastAPI via lifespan), des nodes async pures qui reçoivent `state + session` injectée via functools.partial, et une confiance hybride = `mean(sigmoid(score) for cited)` avec plancher 0.0 si aucune citation valide.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `langgraph` | 1.2.4 | StateGraph, nodes, conditional routing, ainvoke | Stack verrouillé projet |
| `langgraph-checkpoint-postgres` | 3.1.0 | AsyncPostgresSaver — persistance checkpoints Postgres | Stack verrouillé projet |
| `psycopg` | 3.3.4 | Driver Postgres requis par langgraph-checkpoint-postgres (NOT asyncpg) | Dépendance directe du checkpointer |
| `psycopg-pool` | 3.3.1 | AsyncConnectionPool — pool dédié checkpointer | Production best practice |
| `litellm` | 1.88.1 | acompletion async, response_format JSON, routing vers proxy LiteLLM interne | Stack verrouillé projet |

[VERIFIED: npm registry / pip index versions 2026-06-11]

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `openai` | >=1.40.0 (déjà présent) | Client OpenAI utilisé par LiteLLM proxy interne | Déjà dans pyproject.toml |
| `sqlalchemy` | 2.0.50 (déjà présent) | Session async pour passer au nœud retrieve | Déjà utilisé — pipeline RAG |

### Alternatives Considérées

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| psycopg pool dédié | Réutiliser asyncpg/SQLAlchemy | AsyncPostgresSaver ne parle pas asyncpg — psycopg obligatoire |
| langgraph-checkpoint-postgres | checkpoint en mémoire | Viole AGENT-04 (survie redémarrage) |
| LiteLLM acompletion | openai AsyncOpenAI direct | LiteLLM proxy = routing BYO-key souverain, exigence projet |

### Installation

```bash
# Nouvelles dépendances — ajouter à pyproject.toml
uv add langgraph==1.2.4
uv add langgraph-checkpoint-postgres==3.1.0
uv add psycopg==3.3.4
uv add psycopg-pool==3.3.1
uv add litellm==1.88.1
```

[VERIFIED: pip index versions 2026-06-11]

---

## Architecture Patterns

### Structure recommandée `src/agent/`

```
src/agent/
├── __init__.py          # exporte run_agent
├── state.py             # AgentState TypedDict
├── graph.py             # build_graph() → CompiledStateGraph
├── nodes/
│   ├── __init__.py
│   ├── classify.py      # nœud classify — LiteLLM JSON
│   ├── retrieve.py      # nœud retrieve — appelle src.rag.pipeline.retrieve
│   ├── draft.py         # nœud draft — LiteLLM prompt contraint
│   ├── guardrail.py     # nœud guardrail — checks déterministes
│   └── decide.py        # nœud decide — seuil + escalade
├── guardrails.py        # fonctions pures GUARD-01/02/03
└── runner.py            # run_agent(message, conversation_id, session) → AgentResult

src/models/
└── conversation.py      # SQLAlchemy ORM Conversation (table conversations)

src/routers/
└── admin_agent.py       # POST /admin/agent — thin wrapper sur run_agent

alembic/versions/
└── 0004_conversations.py
```

### Pattern 1 — AgentState TypedDict

```python
# Source: CONTEXT.md GA1 + LangGraph docs
from __future__ import annotations
from typing import TypedDict
from uuid import UUID

class AgentState(TypedDict):
    message: str                      # message client entrant
    conversation_id: UUID             # = thread_id LangGraph
    intent: str | None                # classify output
    passages: list[dict] | None       # retrieve output (sérialisable JSON)
    draft: str | None                 # draft output
    citations: list[str] | None       # IDs passages cités (GUARD-02)
    confidence: float | None          # GUARD-03 score
    decision: str | None              # "auto_sent" | "escalated"
    escalation_reason: str | None     # log structuré
```

Note: `list[RankedPassage]` n'est pas directement sérialisable par le checkpointer JSON. Les passages sont sérialisés en `list[dict]` dans le nœud retrieve, reconvertis si nécessaire.

[VERIFIED: LangGraph docs — state must be JSON-serializable for postgres checkpoint]

### Pattern 2 — AsyncPostgresSaver avec psycopg pool

**Dualité de drivers — point critique:**
- SQLAlchemy dans ce projet utilise **asyncpg** (`postgresql+asyncpg://...`)
- AsyncPostgresSaver requiert **psycopg 3** (`postgresql://...` sans driver prefix)
- Les deux coexistent sans conflit : deux pools indépendants sur la même DB
- Le checkpointer gère ses propres tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`) via `setup()` — pas d'Alembic

```python
# Source: official langgraph-checkpoint-postgres docs + PyPI
# src/agent/checkpointer.py

from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from src.config import settings

# Pool dédié au checkpointer — NE PAS réutiliser le pool SQLAlchemy/asyncpg
_checkpoint_pool: AsyncConnectionPool | None = None
_checkpointer: AsyncPostgresSaver | None = None


async def get_checkpointer() -> AsyncPostgresSaver:
    """Retourne le checkpointer singleton (pool psycopg dédié)."""
    global _checkpoint_pool, _checkpointer
    if _checkpointer is None:
        raise RuntimeError("Checkpointer not initialized — call init_checkpointer() at startup")
    return _checkpointer


async def init_checkpointer() -> None:
    """Initialise le pool psycopg + checkpointer. Appeler dans le lifespan FastAPI."""
    global _checkpoint_pool, _checkpointer
    # L'URL SQLAlchemy est postgresql+asyncpg:// — on la convertit pour psycopg
    db_url = str(settings.DATABASE_URL).replace("postgresql+asyncpg://", "postgresql://")
    _checkpoint_pool = AsyncConnectionPool(
        conninfo=db_url,
        max_size=5,                        # pool modeste — agent pas très concurrent en v0
        kwargs={"autocommit": True},       # REQUIS par AsyncPostgresSaver
        open=False,
    )
    await _checkpoint_pool.open()
    _checkpointer = AsyncPostgresSaver(_checkpoint_pool)
    # Crée les tables checkpoint_* si elles n'existent pas — idempotent
    await _checkpointer.setup()


async def close_checkpointer() -> None:
    """Ferme le pool. Appeler dans le teardown du lifespan FastAPI."""
    global _checkpoint_pool, _checkpointer
    if _checkpoint_pool:
        await _checkpoint_pool.close()
    _checkpoint_pool = None
    _checkpointer = None
```

Intégration dans `src/main.py` via `lifespan`:

```python
# Source: FastAPI lifespan pattern
from contextlib import asynccontextmanager
from fastapi import FastAPI
from src.agent.checkpointer import init_checkpointer, close_checkpointer

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_checkpointer()
    yield
    await close_checkpointer()

def create_app() -> FastAPI:
    app = FastAPI(title="Zolv", version="0.1.0", lifespan=lifespan)
    # ...
```

[VERIFIED: psycopg docs, langgraph-checkpoint-postgres PyPI, GitHub gist MSNP1381]

### Pattern 3 — Graphe LangGraph avec routing conditionnel

```python
# Source: LangGraph docs 1.x
from langgraph.graph import StateGraph, START, END
from src.agent.state import AgentState

def build_graph(checkpointer) -> "CompiledStateGraph":
    builder = StateGraph(AgentState)

    builder.add_node("classify", classify_node)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("draft", draft_node)
    builder.add_node("guardrail", guardrail_node)
    builder.add_node("decide", decide_node)

    builder.add_edge(START, "classify")

    # Routing post-classify : smalltalk court-circuite retrieve
    def route_after_classify(state: AgentState) -> str:
        if state["intent"] == "smalltalk":
            return "decide"   # escalade directe (pas de draft KB)
        return "retrieve"

    builder.add_conditional_edges("classify", route_after_classify, {
        "retrieve": "retrieve",
        "decide": "decide",
    })

    builder.add_edge("retrieve", "draft")
    builder.add_edge("draft", "guardrail")
    builder.add_edge("guardrail", "decide")
    builder.add_edge("decide", END)

    return builder.compile(checkpointer=checkpointer)
```

[VERIFIED: LangGraph docs langgraph.graph API]

### Pattern 4 — Nœud classify avec LiteLLM acompletion JSON

```python
# Source: LiteLLM docs + CONTEXT.md GA2
import json
from litellm import acompletion
from src.config import settings

CLASSIFY_SYSTEM = """Tu es un classificateur d'intentions de support client.
Réponds UNIQUEMENT en JSON valide avec la clé "intent".
Valeurs possibles : kb_question, order_status, return, smalltalk, other.
Exemple : {"intent": "kb_question"}"""

async def classify_node(state: AgentState) -> dict:
    response = await acompletion(
        model=settings.CLASSIFY_MODEL,          # alias LiteLLM, ex: "litellm/gpt-4o-mini"
        api_base=settings.LITELLM_BASE_URL,
        api_key=settings.LITELLM_MASTER_KEY,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": CLASSIFY_SYSTEM},
            {"role": "user", "content": state["message"]},
        ],
        max_tokens=50,
        temperature=0.0,
    )
    content = response.choices[0].message.content
    data = json.loads(content)
    intent = data.get("intent", "other")
    if intent not in ("kb_question", "order_status", "return", "smalltalk", "other"):
        intent = "other"
    return {"intent": intent}
```

[VERIFIED: LiteLLM docs json_mode, acompletion async pattern]

### Pattern 5 — Nœud draft avec prompt RAG-only contraint (GUARD-01)

```python
# Source: CONTEXT.md GA3 GUARD-01
DRAFT_SYSTEM = """Tu es un agent de support client.
Réponds UNIQUEMENT à partir des passages fournis dans CONTEXTE.
Si les passages ne contiennent pas la réponse, réponds exactement :
{"draft": null, "citations": []}
Sinon, retourne un JSON avec :
- "draft" : réponse en français, concise, basée uniquement sur le contexte
- "citations" : liste des "id" des passages utilisés (au moins 1)

CONTEXTE :
{context_block}"""

async def draft_node(state: AgentState) -> dict:
    passages = state.get("passages") or []
    if not passages:
        # GUARD-01 : aucun passage → pas de draft, signal pour escalade
        return {"draft": None, "citations": []}

    context_block = "\n\n".join(
        f'[id:{p["id"]}] {p["text"]}' for p in passages
    )
    prompt = DRAFT_SYSTEM.format(context_block=context_block)
    response = await acompletion(
        model=settings.DRAFT_MODEL,
        api_base=settings.LITELLM_BASE_URL,
        api_key=settings.LITELLM_MASTER_KEY,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": state["message"]},
        ],
        max_tokens=512,
        temperature=0.1,
    )
    data = json.loads(response.choices[0].message.content)
    return {
        "draft": data.get("draft"),
        "citations": data.get("citations") or [],
    }
```

### Pattern 6 — Guardrail déterministe (GUARD-02 + GUARD-03)

**Score rerank bge-reranker-v2-m3 :** scores bruts = logits non bornés (intervalle observé : ~-8 à +5). La normalisation sigmoid `1 / (1 + exp(-x))` les ramène à [0,1], ce qui est la transformation standard [VERIFIED: BAAI/bge-reranker-v2-m3 HuggingFace + markaicode.com].

Note importante : dans le code actuel (`src/rag/reranker.py`), le champ s'appelle `score` dans `RankedPassage` (pas `relevance_score` comme dans les tests). Vérifier lors de l'implémentation.

```python
# Source: CONTEXT.md GA3 GUARD-02/03 + HuggingFace bge docs
import math
from src.agent.state import AgentState

# Seuil pertinence : si sigmoid(top_score) < RELEVANCE_FLOOR → aucun passage utile
# 0.30 = sigmoid(-0.847) ≈ score brut -0.85 — passage très peu pertinent
RELEVANCE_FLOOR = 0.30   # à exposer via settings si besoin de tuning


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def compute_confidence(passages: list[dict], citations: list[str]) -> float:
    """Confiance hybride GUARD-03.

    - Trouve les passages cités (par id)
    - Applique sigmoid sur leur score brut rerank
    - Retourne la moyenne, ou 0.0 si aucune citation valide
    """
    if not citations or not passages:
        return 0.0
    id_to_score = {p["id"]: p.get("score", 0.0) for p in passages}
    cited_scores = [sigmoid(id_to_score[cid]) for cid in citations if cid in id_to_score]
    if not cited_scores:
        return 0.0
    return sum(cited_scores) / len(cited_scores)


async def guardrail_node(state: AgentState) -> dict:
    passages = state.get("passages") or []
    draft = state.get("draft")
    citations = state.get("citations") or []

    # GUARD-01 : aucun passage pertinent → escalade directe
    if not passages:
        return {"confidence": 0.0, "escalation_reason": "GUARD-01:no_passages"}

    # Vérification floor pertinence top passage
    top_score = sigmoid(passages[0].get("score", -999.0))
    if top_score < RELEVANCE_FLOOR:
        return {"confidence": 0.0, "escalation_reason": "GUARD-01:low_relevance"}

    # GUARD-01 : draft null (LLM n'a pas pu répondre depuis le contexte)
    if not draft:
        return {"confidence": 0.0, "escalation_reason": "GUARD-01:no_draft"}

    # GUARD-02 : citation obligatoire
    if not citations:
        return {"confidence": 0.0, "escalation_reason": "GUARD-02:no_citations"}

    # GUARD-02 : citations valides (IDs connus)
    passage_ids = {p["id"] for p in passages}
    valid_citations = [c for c in citations if c in passage_ids]
    if not valid_citations:
        return {"confidence": 0.0, "escalation_reason": "GUARD-02:invalid_citations"}

    # GUARD-03 : score hybride
    confidence = compute_confidence(passages, valid_citations)
    return {"confidence": confidence, "citations": valid_citations}
```

### Pattern 7 — Nœud decide + escalade

```python
# Source: CONTEXT.md GA4
import logging
import json
from src.config import settings

logger = logging.getLogger(__name__)

async def decide_node(state: AgentState, session) -> dict:
    """Nœud final : auto-send ou escalade selon le score de confiance."""
    confidence = state.get("confidence") or 0.0
    intent = state.get("intent")
    draft = state.get("draft")
    escalation_reason = state.get("escalation_reason")

    # Cas smalltalk : l'intent passe directement ici sans draft KB
    if intent == "smalltalk":
        decision = "escalated"
        reason = "SMALLTALK:no_kb_answer"
    elif confidence >= settings.CONFIDENCE_THRESHOLD:
        decision = "auto_sent"
        reason = None
    else:
        decision = "escalated"
        reason = escalation_reason or "LOW_CONFIDENCE"

    # Mise à jour table conversations via session SQLAlchemy (AGENT-03, AGENT-04)
    from src.models.conversation import Conversation
    from sqlalchemy import select
    conv = await session.get(Conversation, state["conversation_id"])
    if conv:
        conv.status = decision
        conv.draft = draft    # persiste le draft pour reprise humaine (Phase 5)
        await session.commit()

    # Log structuré décision (CONTEXT.md GA4 observabilité)
    logger.info(json.dumps({
        "event": "agent_decision",
        "conversation_id": str(state["conversation_id"]),
        "intent": intent,
        "decision": decision,
        "confidence": round(confidence, 4),
        "reason": reason,
        "citations": state.get("citations"),
    }))

    return {"decision": decision}
```

**Note sur l'injection de session dans les nœuds :** Les nœuds LangGraph reçoivent uniquement `state`. Pour injecter la session SQLAlchemy dans `decide_node` et `retrieve_node`, utiliser `functools.partial` lors du `add_node` :

```python
import functools
builder.add_node("decide", functools.partial(decide_node, session=session))
builder.add_node("retrieve", functools.partial(retrieve_node, session=session))
```

La session est fournie par `run_agent(message, conversation_id, session)` qui construit le graphe à chaque appel (ou utilise `runner` qui injecte la session via partial). [ASSUMED: pattern functools.partial pour injection session dans LangGraph — vérifier si LangGraph 1.2.4 supporte mieux via config injectable]

### Pattern 8 — run_agent et endpoint admin

```python
# Source: CONTEXT.md GA4 surface de test
# src/agent/runner.py

from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from src.agent.graph import build_graph
from src.agent.checkpointer import get_checkpointer

async def run_agent(
    message: str,
    conversation_id: UUID,
    session: AsyncSession,
) -> dict:
    """Point d'entrée réutilisable — appelé par Phase 5 et POST /admin/agent."""
    checkpointer = await get_checkpointer()
    graph = build_graph(checkpointer)
    config = {"configurable": {"thread_id": str(conversation_id)}}
    result = await graph.ainvoke(
        {"message": message, "conversation_id": conversation_id},
        config=config,
    )
    return {
        "decision": result.get("decision"),
        "draft": result.get("draft"),
        "confidence": result.get("confidence"),
        "citations": result.get("citations"),
        "intent": result.get("intent"),
    }
```

```python
# src/routers/admin_agent.py — thin wrapper
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from uuid import UUID
from src.routers.admin_auth import require_admin_key
from src.db import async_session_factory

router = APIRouter(prefix="/admin", tags=["agent"])

class AgentRequest(BaseModel):
    message: str
    conversation_id: UUID | None = None

@router.post("/agent", dependencies=[Depends(require_admin_key)])
async def run_agent_endpoint(body: AgentRequest):
    import uuid
    from src.agent.runner import run_agent
    from src.models.conversation import Conversation

    conv_id = body.conversation_id or uuid.uuid4()
    async with async_session_factory() as session:
        # Crée ou récupère la conversation
        conv = await session.get(Conversation, conv_id)
        if not conv:
            conv = Conversation(id=conv_id, status="open", channel="admin")
            session.add(conv)
            await session.commit()
        result = await run_agent(body.message, conv_id, session)
    return result
```

### Anti-Patterns à éviter

- **Réutiliser le pool asyncpg/SQLAlchemy pour AsyncPostgresSaver** : incompatible. psycopg est obligatoire.
- **Appeler `checkpointer.setup()` à chaque requête** : idempotent mais lent. Appeler une seule fois au startup.
- **Stocker `list[RankedPassage]` dans le state directement** : les dataclasses frozen ne sont pas JSON-sérialisables par le checkpointer. Convertir en `list[dict]` dans le nœud retrieve.
- **Construire le graphe à chaque requête** : `build_graph()` est léger mais appeler `compile()` génère de la mémoire. Compiler une fois et réutiliser. [ASSUMED: vérifier si compilé graph est thread-safe en async]
- **f-strings avec input utilisateur dans les prompts** : utiliser `.format()` avec des placeholders contrôlés pour limiter la surface d'injection.
- **Logger le message client en entier** : risque PII. Logger uniquement intent + confidence + decision.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Persistance état conversation | Serialisation manuelle JSON dans Postgres | AsyncPostgresSaver | Gère checkpoints, blobs, migrations, replay |
| Routing conditionnel entre nœuds | if/else dans un dispatcher | `add_conditional_edges` LangGraph | Traçable, visualisable, testable en isolation |
| Pool de connexions psycopg | asyncio.Queue de connexions | `psycopg_pool.AsyncConnectionPool` | Reconnexion auto, health check, max_size |
| Normalisation score cross-encoder | Normalisation min/max dynamique | `sigmoid(raw_score)` | Stable, monotone, pas de dépendance aux valeurs du batch |

---

## Common Pitfalls

### Pitfall 1 — Driver mismatch (asyncpg vs psycopg)

**What goes wrong:** `AsyncPostgresSaver(engine)` passé le SQLAlchemy engine asyncpg → TypeError ou connexion silencieusement échouée.
**Why:** AsyncPostgresSaver attend un `psycopg_pool.AsyncConnectionPool`, pas un `sqlalchemy.AsyncEngine`.
**How to avoid:** Pool psycopg séparé, URL sans prefix `+asyncpg`, kwargs `autocommit=True`.
**Warning signs:** `AttributeError: 'AsyncEngine' has no attribute 'connection'` au premier checkpoint.

### Pitfall 2 — State non-sérialisable

**What goes wrong:** `list[RankedPassage]` (dataclass frozen) dans le state → `TypeError: Object of type RankedPassage is not JSON serializable` lors du checkpoint.
**Why:** Le checkpointer postgres sérialise l'état en JSON/msgpack.
**How to avoid:** Le nœud retrieve convertit en `list[dict]` (les passages sont déjà des dicts avant d'être construits en RankedPassage — revenir au dict intermédiaire ou appeler `dataclasses.asdict()`).
**Warning signs:** Erreur levée dans `checkpointer.aput()` après le nœud retrieve.

### Pitfall 3 — setup() non-appelé

**What goes wrong:** Premier appel `ainvoke` → `psycopg.errors.UndefinedTable: relation "checkpoints" does not exist`.
**Why:** Les tables checkpointer ne sont pas créées par Alembic, uniquement par `checkpointer.setup()`.
**How to avoid:** Appeler `await checkpointer.setup()` une fois dans le lifespan FastAPI, avant la première requête.
**Warning signs:** Erreur PG au premier `ainvoke` seulement.

### Pitfall 4 — Score rerank brut dans [0,1] sans transformation

**What goes wrong:** `confidence = passages[0].score` → valeurs négatives ou > 1 → le seuil 0.85 ne fonctionne jamais ou toujours.
**Why:** Les scores bruts bge-reranker-v2-m3 sont des logits non bornés (observé : -8 à +5).
**How to avoid:** Toujours appliquer `sigmoid(raw_score)` avant comparaison avec le seuil.
**Warning signs:** Confidence > 1.0 ou toujours < 0 dans les logs.

### Pitfall 5 — Pipeline mode conflict avec AsyncConnectionPool

**What goes wrong:** `AsyncPostgresSaver(pool, pipeline=True)` → `ValueError: pipeline mode requires a single Connection, not ConnectionPool`.
**Why:** Le mode pipeline psycopg ne supporte pas les pools.
**How to avoid:** Ne jamais passer `pipeline=True` avec un pool. Le mode pool (sans pipeline) suffit en production.

### Pitfall 6 — PII dans les logs

**What goes wrong:** `logger.info(f"message client: {state['message']}")` → données personnelles dans les logs, violation RGPD.
**Why:** Le message client peut contenir nom, email, numéro de commande.
**How to avoid:** Logger uniquement `intent`, `confidence`, `decision`, `conversation_id`. Jamais le `message` raw ni le `draft`.

### Pitfall 7 — Injection de session non thread-safe

**What goes wrong:** Session SQLAlchemy partagée entre plusieurs invocations concurrentes via closure → `sqlalchemy.exc.InvalidRequestError`.
**Why:** Une `AsyncSession` n'est pas thread-safe ni concurrent-safe.
**How to avoid:** Créer une session par appel `run_agent()` via `async with async_session_factory() as session:`.

---

## Code Examples

### Conversion RankedPassage → dict dans le nœud retrieve

```python
# Source: src/rag/models.py (RankedPassage frozen dataclass) + pattern RESEARCH
import dataclasses
from src.rag.pipeline import retrieve as rag_retrieve

async def retrieve_node(state: AgentState, session) -> dict:
    passages_raw = await rag_retrieve(
        session=session,
        query=state["message"],
        top_k=20,
        top_n=5,
    )
    # Sérialiser en list[dict] pour compatibilité checkpointer JSON
    # Le champ 'score' du RankedPassage est conservé pour GUARD-03
    passages_dicts = []
    for p in passages_raw:
        d = dataclasses.asdict(p)
        # UUID non sérialisable nativement → str
        d["document_id"] = str(d["document_id"])
        passages_dicts.append(d)
    return {"passages": passages_dicts}
```

### Mock LiteLLM dans pytest avec pytest-httpx

```python
# Source: pattern existant tests/rag/test_reranker.py — même pattern httpx_mock
# Les appels LiteLLM passent par httpx → mockables avec HTTPXMock

from pytest_httpx import HTTPXMock
import json

async def test_classify_node_kb_question(httpx_mock: HTTPXMock) -> None:
    """Teste le nœud classify — mock LiteLLM proxy HTTP."""
    # LiteLLM proxy répond sur LITELLM_BASE_URL/chat/completions
    httpx_mock.add_response(
        method="POST",
        url="http://litellm:4000/chat/completions",
        json={
            "choices": [{"message": {"content": '{"intent": "kb_question"}'}}],
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )
    from src.agent.nodes.classify import classify_node
    state = {"message": "Comment retourner un article ?", "conversation_id": "..."}
    result = await classify_node(state)
    assert result["intent"] == "kb_question"
```

### Test de persistance checkpointer (pattern cross-restart)

```python
# Source: Pattern tests intégration projet — vrai Postgres (pas de mock DB)
# Test AGENT-04 : l'état survit à une "recréation" du graphe

@pytest.mark.integration
async def test_checkpoint_persists_across_graph_restart(db_session):
    """AGENT-04 : le state LangGraph est récupérable après recréation du graphe."""
    from psycopg_pool import AsyncConnectionPool
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from langgraph.graph import StateGraph, START, END
    import uuid

    db_url = str(settings.DATABASE_URL).replace("postgresql+asyncpg://", "postgresql://")
    thread_id = str(uuid.uuid4())

    async with AsyncConnectionPool(
        conninfo=db_url, max_size=2, kwargs={"autocommit": True}, open=True
    ) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()

        # Run 1 — créer le checkpoint
        graph1 = build_test_graph(checkpointer)
        config = {"configurable": {"thread_id": thread_id}}
        await graph1.ainvoke({"message": "test", "conversation_id": uuid.UUID(thread_id)}, config)

        # Simulate restart — recréer le graphe avec le MÊME checkpointer/pool
        graph2 = build_test_graph(checkpointer)
        state = await graph2.aget_state(config)
        assert state is not None, "AGENT-04: state doit persister après recréation du graphe"
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| LangGraph 0.x `add_node(str, fn)` | LangGraph 1.x identique mais `StateGraph(TypedDict)` obligatoire | v1.0.0 | API stable, TypedDict préféré à dict nu |
| `langgraph-checkpoint-postgres` 2.x | 3.x (breaking: pool kwargs) | mars 2026 | `open=False` + `await pool.open()` recommandé |
| `response_format="json_object"` litellm | `response_format={"type": "json_object"}` ou Pydantic model | litellm 1.x | Format dict recommandé, Pydantic aussi supporté |
| NeMo Guardrails runtime | Checks déterministes in-graph | v0 Zolv (GA3) | Moins de services, même garantie v0 |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `functools.partial` est la bonne technique pour injecter `session` dans les nœuds LangGraph | Architecture Patterns Pattern 3/7 | Peut nécessiter une autre injection (RunnableConfig, contexte global) — refactoring des nœuds |
| A2 | `build_graph()` compilé une seule fois est concurrent-safe avec AsyncPostgresSaver | Anti-Patterns | Nécessiterait de recréer le graphe par requête (overhead minimal) |
| A3 | `LITELLM_BASE_URL/chat/completions` est l'URL interceptée par HTTPXMock pour les appels LiteLLM proxy | Code Examples (mock) | L'URL exacte dépend de la config LiteLLM proxy — à vérifier avec `httpx_mock.get_requests()` |

---

## Open Questions

1. **Injection session dans les nœuds LangGraph**
   - What we know: LangGraph nodes reçoivent uniquement `state: AgentState`
   - What's unclear: LangGraph 1.2.4 supporte-t-il un second paramètre `config: RunnableConfig` avec store injectable, ou faut-il `functools.partial` ?
   - Recommendation: Partir sur `functools.partial` (testé, idiomatique Python), explorer `RunnableConfig` si partial pose problème en tests

2. **URL exacte du proxy LiteLLM pour httpx_mock**
   - What we know: LiteLLM proxy écoute sur `settings.LITELLM_BASE_URL` (http://litellm:4000)
   - What's unclear: L'URL interne exacte (`/chat/completions` ou `/v1/chat/completions`) interceptée par httpx
   - Recommendation: Ajouter un test unitaire basique qui capture la vraie URL avec `httpx_mock.get_requests()` lors de l'implémentation Wave 0

3. **Schéma précis `conversations.draft`**
   - What we know: La table `conversations` doit stocker le draft pour reprise humaine (Phase 5)
   - What's unclear: TEXT ou JSONB ? Taille maximale ?
   - Recommendation: TEXT nullable, taille non bornée en v0 (JSONB serait over-engineering)

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Postgres (localhost:5432) | AGENT-04 checkpointer, tests intégration | Supposé disponible (Phase 2/3 le prouvent) | 15+ | — |
| Redis | Arq workers (pas cette phase) | Hors scope | — | — |
| psycopg (PyPI) | AsyncPostgresSaver | A installer | 3.3.4 | — |
| psycopg-pool (PyPI) | AsyncConnectionPool | A installer | 3.3.1 | — |
| langgraph (PyPI) | StateGraph | A installer | 1.2.4 | — |
| langgraph-checkpoint-postgres (PyPI) | AsyncPostgresSaver | A installer | 3.1.0 | — |
| litellm (PyPI) | acompletion | A installer | 1.88.1 | — |
| LiteLLM proxy (http://litellm:4000) | Nœuds classify + draft | Docker Compose (déjà présent Phase 1) | — | httpx_mock en CI |

**Missing dependencies with no fallback:** aucun — tous les packages sont disponibles sur PyPI.

**Missing dependencies with fallback:** LiteLLM proxy (http://litellm:4000) est indisponible en CI unitaire → remplacé par httpx_mock (pattern établi en Phase 3).

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio 0.24 |
| Config file | pyproject.toml `[tool.pytest.ini_options]` |
| Quick run command | `rtk pytest tests/agent/ -x` |
| Full suite command | `rtk pytest --cov=src --cov-report=term-missing` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AGENT-01 | classify_node retourne intent valide (5 classes) | unit | `rtk pytest tests/agent/test_classify.py -x` | ❌ Wave 0 |
| AGENT-01 | intent "other" si JSON malformé ou hors-taxonomie | unit | `rtk pytest tests/agent/test_classify.py::test_classify_fallback -x` | ❌ Wave 0 |
| AGENT-02 | route smalltalk → decide (skip retrieve) | unit | `rtk pytest tests/agent/test_graph.py::test_smalltalk_routing -x` | ❌ Wave 0 |
| AGENT-02 | route kb_question → retrieve → draft → guardrail → decide | unit | `rtk pytest tests/agent/test_graph.py::test_full_pipeline_routing -x` | ❌ Wave 0 |
| AGENT-03 | confidence >= 0.85 → decision="auto_sent" | unit | `rtk pytest tests/agent/test_decide.py::test_auto_sent -x` | ❌ Wave 0 |
| AGENT-03 | confidence < 0.85 → decision="escalated" + conversation.status="escalated" | integration | `rtk pytest tests/agent/test_decide.py::test_escalade -x` | ❌ Wave 0 |
| AGENT-04 | state checkpoint récupérable après recréation graphe | integration | `rtk pytest tests/agent/test_checkpoint.py::test_checkpoint_persists -x` | ❌ Wave 0 |
| GUARD-01 | passages vides → confidence=0.0, escalation_reason GUARD-01 | unit | `rtk pytest tests/agent/test_guardrail.py::test_guard01_no_passages -x` | ❌ Wave 0 |
| GUARD-01 | top_score < RELEVANCE_FLOOR → escalade | unit | `rtk pytest tests/agent/test_guardrail.py::test_guard01_low_relevance -x` | ❌ Wave 0 |
| GUARD-02 | citations absentes → confidence=0.0 | unit | `rtk pytest tests/agent/test_guardrail.py::test_guard02_no_citations -x` | ❌ Wave 0 |
| GUARD-02 | citations avec ID inconnu → confidence=0.0 | unit | `rtk pytest tests/agent/test_guardrail.py::test_guard02_invalid_citations -x` | ❌ Wave 0 |
| GUARD-03 | confidence = mean(sigmoid(score)) sur passages cités | unit | `rtk pytest tests/agent/test_guardrail.py::test_guard03_confidence_formula -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `rtk pytest tests/agent/ -x`
- **Per wave merge:** `rtk pytest --cov=src --cov-report=term-missing`
- **Phase gate:** Full suite green avant `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `tests/agent/__init__.py`
- [ ] `tests/agent/conftest.py` — fixtures: `mock_passages`, `seeded_conversation`, `agent_checkpointer`
- [ ] `tests/agent/test_classify.py` — couvre AGENT-01
- [ ] `tests/agent/test_graph.py` — couvre AGENT-02 (routing)
- [ ] `tests/agent/test_guardrail.py` — couvre GUARD-01/02/03
- [ ] `tests/agent/test_decide.py` — couvre AGENT-03
- [ ] `tests/agent/test_checkpoint.py` — couvre AGENT-04 (intégration vrai Postgres)
- [ ] `tests/agent/test_runner.py` — couvre run_agent() end-to-end (httpx_mock LiteLLM)
- [ ] `tests/test_router_agent.py` — couvre POST /admin/agent endpoint

---

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | X-Admin-Key timing-safe (déjà implémenté admin_auth.py) |
| V3 Session Management | no | Pas de session user dans cette phase |
| V4 Access Control | yes | `require_admin_key` dependency sur POST /admin/agent |
| V5 Input Validation | yes | Longueur max `message` (borne DoS), validation intent enum |
| V6 Cryptography | no | Pas de crypto directe — LLM keys via env |

### Known Threat Patterns for LLM Agent Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| **Prompt injection directe** (via message client) | Tampering | Taille max message (ex: 2000 chars), pas de construction f-string avec message brut dans le system prompt |
| **Prompt injection indirecte** (via KB poisonnée) | Tampering | GUARD-01 : le draft ne peut citer que les passages passés dans le contexte, pas d'exécution arbitraire |
| **PII leak dans logs** | Information Disclosure | Logger uniquement intent/confidence/decision/conversation_id — JAMAIS le message ni le draft |
| **DoS via message très long** | Denial of Service | Borner `message` à 2000 chars max dans le body Pydantic (pattern établi — admin_ingest a `MAX_UPLOAD_BYTES`) |
| **Hallucination forcée** | Tampering | GUARD-01/02 : réponse null si pas de contexte + citation obligatoire validée déterministiquement |
| **Exposition clé LLM** | Information Disclosure | `LITELLM_MASTER_KEY` via `SecretStr` pydantic-settings (pattern établi config.py) |
| **Fuite draft escaladé** | Information Disclosure | `conversation.draft` = TEXT en DB — accès uniquement via endpoint admin authentifié (Phase 5) |

### OWASP LLM Top 10 2025 — Coverage

- **LLM01 Prompt Injection** : GUARD-01 (prompt contraint contexte) + validation longueur input
- **LLM06 Excessive Agency** : Décision humaine sur escalade — agent ne peut qu'escalader, pas agir
- **LLM08 Vector/Embedding Weaknesses** : KB poisoning → hors scope v0 (ingestion admin-only)

[VERIFIED: OWASP Top 10 for LLM Applications 2025, genai.owasp.org]

---

## Project Constraints (from CLAUDE.md)

| Directive | Impact sur la phase |
|-----------|---------------------|
| Tests sur vrai Postgres uniquement (pas de mock DB) | Tests AGENT-04 et intégration checkpoint sur vrai Postgres de test |
| pytest-httpx HTTPXMock pour stubs HTTP en CI | Mock LiteLLM proxy (`/chat/completions`) via httpx_mock dans tous les tests unitaires classify/draft |
| Migrations Alembic typées, `op.execute` réservé aux fonctions SQL | Migration 0004 `conversations` en API typée uniquement |
| Bornes DoS sur les entrées (pattern établi) | `message` limité à 2000 chars dans `AgentRequest` Pydantic |
| Secrets via `SecretStr` pydantic-settings | `LITELLM_MASTER_KEY` déjà `str` → vérifier si besoin `SecretStr` |
| Logger avec contexte, pas de swallow silencieux | Nœud decide : `logger.info(json.dumps({...}))` structuré |
| Type hints sur toutes les fonctions publiques | Tous les nœuds et `run_agent()` typés avec `AgentState` |
| Immutabilité : ne pas muter les objets existants | `AgentState` est immutable via retour de dict partiel par chaque nœud |

---

## Sources

### Primary (HIGH confidence)

- pip registry 2026-06-11 — versions pinned langgraph 1.2.4, langgraph-checkpoint-postgres 3.1.0, psycopg 3.3.4, psycopg-pool 3.3.1, litellm 1.88.1
- [langgraph-checkpoint-postgres PyPI](https://pypi.org/project/langgraph-checkpoint-postgres/) — dépendance psycopg, usage AsyncPostgresSaver, setup()
- [LangGraph aio.py GitHub](https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/langgraph/checkpoint/postgres/aio.py) — tables créées, types de connexion acceptés
- [LiteLLM JSON mode docs](https://docs.litellm.ai/docs/completion/json_mode) — response_format, acompletion async pattern
- [BAAI/bge-reranker-v2-m3 HuggingFace](https://huggingface.co/BAAI/bge-reranker-v2-m3) — scores bruts non bornés, sigmoid normalization
- src/rag/models.py, src/rag/pipeline.py, src/config.py, tests/conftest.py — code existant vérifié

### Secondary (MEDIUM confidence)

- [lordpatil.com LangGraph Postgres checkpointer internals](https://blog.lordpatil.com/posts/langgraph-postgres-checkpointer/) — tables checkpoint_*, architecture
- [GitHub gist MSNP1381](https://gist.github.com/MSNP1381/68cb803fd3f8010b1ddd80d3a6d66a05) — pattern AsyncConnectionPool + AsyncPostgresSaver
- [tadeodonegana.com Scaling LangGraph Postgres](https://tadeodonegana.com/posts/scaling-langgraph-postgres-checkpointer/) — Alembic coexistence pattern
- [OWASP LLM01:2025](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) — prompt injection mitigations

### Tertiary (LOW confidence)

- [markaicode.com BGE Reranker guide](https://markaicode.com/bge-reranker-cross-encoder-reranking-rag/) — score range examples (cross-verified avec HuggingFace)

---

## Metadata

**Confidence breakdown:**

- Standard Stack: HIGH — versions vérifiées pip registry 2026-06-11
- Architecture (LangGraph API): HIGH — vérifiée docs officiels + aio.py source
- Architecture (session injection): MEDIUM — functools.partial idiomatique mais non testé avec LangGraph 1.2.4 spécifiquement
- Pitfalls (driver mismatch): HIGH — confirmé par multiples issues GitHub
- Pitfalls (score sigmoid): HIGH — confirmé HuggingFace docs + localaimaster.com
- Security (OWASP): HIGH — source officielle OWASP 2025

**Research date:** 2026-06-11
**Valid until:** 2026-07-11 (stable — LangGraph 1.x, psycopg 3.x, bge-reranker stable)
