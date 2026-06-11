# Phase 6: Dashboard + éval — Research

**Researched:** 2026-06-11
**Domain:** FastAPI stats aggregation + RAGAS 0.4.3 offline eval + React SPA extension
**Confidence:** HIGH (stack verified from wheel inspection + codebase grep)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- Dashboard = 2nd route dans la SPA admin existante (`frontend/inbox/`). React state nav, zéro nouvelle dépendance router.
- `GET /admin/conversations` (filtre par statut, pagination) + `GET /admin/stats` (SQL agg côté serveur). X-Admin-Key auth.
- Taux de résolution = `(auto_sent + resolved) / total` sur une période (param `period` : 7j / 30j / all). Nombre d'escalades = count(status=escalated).
- RAGAS CLI `python -m src.eval` → rapport JSON (`eval/report.json`) + table imprimée. Métriques : faithfulness, answer_relevancy, context_precision.
- Golden dataset `eval/golden.jsonl` (~10-15 questions FR). RAGAS routé sur LiteLLM/Infinity local — zéro egress.
- Graphiques : chiffres + cartes CSS seulement. Zéro librairie de charting.
- Gate CI : non en v0 (rapport informatif).

### Claude's Discretion
- Schéma exact des réponses `/admin/conversations` et `/admin/stats` (champs, pagination cursor vs offset).
- Pins exacts RAGAS + deps (ragas, datasets, langchain) compatibles Python 3.13 ; wiring LiteLLM↔RAGAS.
- Contenu précis du golden dataset (questions/ground-truth).
- Découpage du module `src/eval/` et du router dashboard.
- Bornes/format du sélecteur de période ; tri/filtre par défaut de la table.
- Intégration de la dépendance RAGAS au Docker (image principale vs extra optionnel `[eval]`).

### Deferred Ideas (OUT OF SCOPE)
- Observabilité Langfuse + traces + alertes de dérive (OBS-01).
- Gate CI DeepEval bloquant (OBS-02).
- LLM-as-judge en échantillon runtime (OBS-03).
- Graphiques/tendances avancés, export CSV, multi-tenant dashboard.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DASH-01 | Admin peut voir la liste des conversations | GET /admin/conversations + ConversationsTable React |
| DASH-02 | Admin peut voir le taux de résolution et le nombre d'escalades | GET /admin/stats SQL agg + StatCard React |
| EVAL-01 | Une éval offline RAGAS tourne contre un golden dataset | src/eval CLI + golden.jsonl + RAGAS 0.4.3 wiring |
</phase_requirements>

---

## Summary

Phase 6 clôt le milestone v0 en ajoutant deux surfaces : (1) un dashboard admin dans la SPA existante, exposant la liste complète des conversations et deux KPIs calculés côté serveur ; (2) un CLI d'évaluation offline RAGAS qui mesure faithfulness, answer_relevancy et context_precision sur un golden dataset FR de 10-15 questions.

La stack est entièrement contrainte : même FastAPI, même SQLAlchemy async, même React/Vite/tokens CSS qu'en Phase 5. La seule nouvelle dépendance significative est `ragas==0.4.3` — son API a changé entre 0.2 et 0.4 (LangchainLLMWrapper déprécié → llm_factory ; evaluate() conservé mais dataset schema renommé). La dépendance doit être isolée dans un groupe optionnel `[eval]` pour ne pas alourdir l'image de production.

Le point de vigilance principal est la compatibilité RAGAS 0.4.3 avec le stack LiteLLM/Infinity souverain : `llm_factory()` accepte un client OpenAI pointant sur `settings.LITELLM_BASE_URL` ; les embeddings utilisent `OpenAIEmbeddings` du même package en passant le même client. Côté backend, l'agrégation SQL est triviale sur les volumes v0 — un index sur `(status, created_at)` peut attendre v1.

**Primary recommendation:** Trois plans distincts — (1) backend stats+conversations RED→GREEN avec vrais seeds Postgres, (2) eval CLI+golden dataset, (3) frontend dashboard. Cette séquence permet de vérifier les endpoints avant de les consommer côté React.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| ragas | 0.4.3 | Métriques RAG offline (faithfulness, answer_relevancy, context_precision) | Dernière version stable PyPI [VERIFIED: pip registry] |
| langchain-openai | 1.3.0 | ChatOpenAI pour le juge LLM RAGAS (via LangchainLLMWrapper interne) | Requis par ragas 0.4.3 comme transitive dep [VERIFIED: wheel METADATA] |
| langchain-community | 0.4.2 | Requis transitivement par ragas | Requis par ragas 0.4.3 [VERIFIED: wheel METADATA] |
| datasets | >=4.0.0 | EvaluationDataset RAGAS | Requis explicitement par ragas 0.4.3 wheel [VERIFIED: wheel METADATA] |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| openai | >=1.40.0 | Client OpenAI pointant sur LiteLLM proxy (déjà dans pyproject) | Wiring llm_factory + OpenAIEmbeddings |
| instructor | (transitive) | Backend structured output de llm_factory | Installé auto avec ragas |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ragas.llms.llm_factory | LangchainLLMWrapper | LangchainLLMWrapper toujours fonctionnel dans 0.4.3 (DeprecationHelper, pas supprimé) mais émettra un warning ; préférer llm_factory |
| ragas.metrics.collections.ContextPrecision (avec reference) | ContextUtilization (sans reference) | ContextPrecision nécessite un champ `reference` dans le dataset ; ContextUtilization utilise la réponse générée — utiliser ContextPrecision car le golden dataset a des ground_truths |
| evaluate() synchrone | aevaluate() async | evaluate() applique nest_asyncio pour fonctionner en contexte sync — OK pour un CLI offline ; aevaluate() préférable dans un contexte async existant |

**Installation (groupe optionnel `[eval]`):**
```bash
# Ajouter dans pyproject.toml [dependency-groups]
# eval = ["ragas==0.4.3", "langchain-openai>=1.3.0", "langchain-community>=0.4.2", "datasets>=4.0.0"]
uv sync --group eval
```

**Version verification:** [VERIFIED: pip registry 2026-06-11]
- ragas: 0.4.3 (latest)
- langchain-openai: 1.3.0 (latest)
- langchain-community: 0.4.2 (latest)
- datasets: 5.0.0 disponible, ragas requiert >=4.0.0

---

## Architecture Patterns

### Recommended Project Structure (additions Phase 6)

```
src/
  routers/
    admin_dashboard.py     # GET /admin/conversations + GET /admin/stats
  eval/
    __init__.py            # vide — package marker
    __main__.py            # entry point python -m src.eval
    runner.py              # collect_samples() + run_ragas() → EvaluationResult
    dataset.py             # load_golden() → list[SingleTurnSample]
    report.py              # write_report(result, path) + print_table(result)

eval/
  golden.jsonl             # golden dataset (~10-15 Q FR, commité)

frontend/inbox/src/
  components/
    DashboardLayout.tsx    # nav tabs + content wrapper (06-UI-SPEC)
    StatCard.tsx           # KPI card number+label+optional CSS bar
    PeriodSelector.tsx     # 7j/30j/Tout toggle
    ConversationsTable.tsx # table + filtre statut + pagination
    StatusBadge.tsx        # EXTEND: add auto_sent variant
  hooks/
    useDashboard.ts        # fetch /admin/stats + /admin/conversations, state
  styles/
    dashboard.css          # layout rules only (no token re-declarations)

tests/
  test_router_admin_dashboard.py   # RED→GREEN DASH-01/02 endpoints
  eval/
    __init__.py
    test_eval_runner.py    # EVAL-01 eval CLI runner (mock LLM)
    test_eval_dataset.py   # dataset loader golden.jsonl
```

### Pattern 1: SQLAlchemy async aggregation (DASH-02)

**What:** Agrégation SQL pour stats avec filtre de période — requête async sur `conversations`.
**When to use:** Endpoint `GET /admin/stats?period=7d|30d|all`.

```python
# Source: codebase pattern (Phase 4-5) + SQLAlchemy 2.0 async docs
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select, case
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.conversation import Conversation

async def get_stats(session: AsyncSession, period: str) -> dict:
    now = datetime.now(tz=timezone.utc)
    cutoff: datetime | None = None
    if period == "7d":
        cutoff = now - timedelta(days=7)
    elif period == "30d":
        cutoff = now - timedelta(days=30)
    # "all" → cutoff=None

    q = select(
        func.count().label("total"),
        func.count(
            case((Conversation.status.in_(["auto_sent", "resolved"]), 1))
        ).label("resolved_count"),
        func.count(
            case((Conversation.status == "escalated", 1))
        ).label("escalated_count"),
    ).select_from(Conversation)

    if cutoff is not None:
        q = q.where(Conversation.created_at >= cutoff)

    row = (await session.execute(q)).one()
    total = row.total or 0
    resolution_rate = round(row.resolved_count / total * 100, 1) if total > 0 else 0.0
    return {
        "total": total,
        "resolution_rate": resolution_rate,
        "escalated_count": row.escalated_count,
        "period": period,
    }
```

**Note sur l'index :** À v0 volumes (centaines de conversations), l'index sur `(status, created_at)` n'est pas nécessaire. La migration 0006 peut l'ajouter en v1 si les volumes justifient. [ASSUMED: volumes v0 < 10k rows, full scan acceptable]

### Pattern 2: Conversations list avec pagination offset (DASH-01)

**What:** Liste paginée de toutes les conversations avec filtre de statut.
**When to use:** `GET /admin/conversations?status=&page=1&page_size=20`.

```python
# Source: codebase pattern admin_inbox.py Phase 5
from sqlalchemy import select
from src.models.conversation import Conversation
from src.models.message import Message

PAGE_SIZE_MAX = 100  # borne DoS

async def list_conversations(
    session: AsyncSession,
    status: str | None,
    page: int,
    page_size: int,
) -> dict:
    page_size = min(page_size, PAGE_SIZE_MAX)
    offset = (page - 1) * page_size

    # Count total (même filtre)
    count_q = select(func.count()).select_from(Conversation)
    if status:
        count_q = count_q.where(Conversation.status == status)
    total = (await session.execute(count_q)).scalar_one()

    # Fetch page
    q = (
        select(Conversation)
        .order_by(Conversation.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    if status:
        q = q.where(Conversation.status == status)

    convs = (await session.execute(q)).scalars().all()

    # Aperçu : premier message user de chaque conversation (sous-requête ou JOIN)
    # Approche simple v0 : N+1 acceptable pour page_size<=20 ; JOIN pour v1
    items = []
    for c in convs:
        first_msg = await _get_first_user_message(session, c.id)
        items.append({
            "id": str(c.id),
            "status": c.status,
            "created_at": c.created_at.isoformat(),
            "preview": (first_msg.content[:100] if first_msg else None),
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }
```

**Choix offset vs keyset :** Offset retenu pour v0 — tri par `created_at DESC` sans curseur, simplicité > performance. Keyset en v1 si volumes justifient. [ASSUMED]

### Pattern 3: RAGAS 0.4.3 wiring LiteLLM souverain

**What:** Brancher RAGAS sur le proxy LiteLLM local (settings.LITELLM_BASE_URL) pour le juge LLM ET les embeddings — zéro egress.

```python
# Source: ragas 0.4.3 wheel inspection [VERIFIED] + docs.ragas.io LLM adapters
from openai import AsyncOpenAI
from ragas.llms import llm_factory
from ragas.embeddings import OpenAIEmbeddings
from ragas.metrics.collections import Faithfulness, AnswerRelevancy, ContextPrecision
from ragas import evaluate, EvaluationDataset, SingleTurnSample
from src.config import settings

# Juge LLM — via LiteLLM proxy (modèle configuré, ex: gpt-4o-mini alias)
_client = AsyncOpenAI(
    api_key=settings.LITELLM_MASTER_KEY,
    base_url=f"{settings.LITELLM_BASE_URL}/v1",
)
judge_llm = llm_factory(
    settings.DRAFT_MODEL,   # alias LiteLLM ex: "gpt-4o-mini"
    client=_client,
    adapter="litellm",      # forcer litellm adapter pour proxy OpenAI-compatible
)

# Embeddings — mêmes modèles bge-m3 déjà routés
embed_client = AsyncOpenAI(
    api_key=settings.LITELLM_MASTER_KEY,
    base_url=f"{settings.LITELLM_BASE_URL}/v1",
)
judge_embeddings = OpenAIEmbeddings(
    client=embed_client,
    model=settings.EMBED_MODEL,  # "bge-m3"
)

# Métriques (collections API, non dépréciées)
METRICS = [
    Faithfulness(llm=judge_llm),
    AnswerRelevancy(llm=judge_llm, embeddings=judge_embeddings),
    ContextPrecision(llm=judge_llm),   # requiert reference dans le dataset
]

# Dataset schema RAGAS 0.4.3 — SingleTurnSample
sample = SingleTurnSample(
    user_input="Quel est le délai de retour ?",           # question
    response="Vous avez 30 jours pour retourner...",       # réponse générée
    retrieved_contexts=["Politique retours : 30 jours..."], # liste de strings
    reference="30 jours",                                  # ground_truth
)

dataset = EvaluationDataset(samples=[sample])
result = evaluate(dataset=dataset, metrics=METRICS)
```

**Note critique :** Dans RAGAS 0.4.3, les metrics sont dans `ragas.metrics.collections` (API stable). Les imports depuis `ragas.metrics` (ex: `from ragas.metrics import Faithfulness`) passent via `__getattr__` et émettent un warning de dépréciation mais fonctionnent. Utiliser `ragas.metrics.collections` directement. [VERIFIED: wheel inspection]

### Pattern 4: Golden dataset JSONL

**What:** Format `.jsonl` du golden dataset commité dans `eval/golden.jsonl`.

```jsonl
{"question": "Quel est le délai légal de retour ?", "ground_truth": "30 jours selon nos CGV.", "contexts": ["Selon nos conditions générales, le délai de retour est de 30 jours..."]}
{"question": "Comment créer un compte ?", "ground_truth": "Via le formulaire d'inscription sur la page d'accueil.", "contexts": ["Pour créer un compte, rendez-vous sur notre page d'accueil..."]}
```

**Champs :**
- `question` : question client FR
- `ground_truth` : réponse de référence (obligatoire pour ContextPrecision + reference pour éval)
- `contexts` : (optionnel dans golden) — liste de passages de référence. Si absent, le runner `collect_samples()` appelle `retrieve()` sur la KB pour obtenir les contextes réels, ce qui est plus représentatif.

**Recommandation :** Ne PAS stocker les contexts dans golden.jsonl. Le runner appelle `pipeline.retrieve()` + `run_agent()` au moment de l'éval pour produire `retrieved_contexts` et `response` réels. Seuls `question` + `ground_truth` sont commités.

### Pattern 5: Eval runner offline

```python
# src/eval/runner.py
import asyncio
import json
from pathlib import Path
from src.eval.dataset import load_golden
from src.db import async_session_factory

async def collect_samples(golden_path: Path) -> list:
    """Pour chaque question golden : retrieve contexts + run_agent → SingleTurnSample."""
    from src.rag.pipeline import retrieve
    from src.agent.runner import run_agent
    from ragas import SingleTurnSample
    import uuid

    rows = load_golden(golden_path)
    samples = []
    async with async_session_factory() as session:
        for row in rows:
            passages = await retrieve(session, row["question"])
            contexts = [p.text for p in passages]
            conv_id = uuid.uuid4()
            result = await run_agent(row["question"], conv_id, session)
            samples.append(SingleTurnSample(
                user_input=row["question"],
                response=result["draft"] or "",
                retrieved_contexts=contexts,
                reference=row["ground_truth"],
            ))
    return samples
```

### Anti-Patterns to Avoid

- **Import depuis `ragas.metrics` sans `collections`** : fonctionne mais déprécié dans 0.4.3, imports via `__getattr__` ; utiliser `ragas.metrics.collections.Faithfulness` etc.
- **LangchainLLMWrapper direct** : toujours fonctionnel mais wrappe un DeprecationHelper dans 0.4.3 ; utiliser `llm_factory()`.
- **Passer `base_url` sans `/v1`** : LiteLLM proxy expose les endpoints sous `/v1/chat/completions` etc. ; le client OpenAI attend `base_url` = racine + `/v1`.
- **Calcul résolution rate côté front** : liste paginée = calcul partial (faux). L'agrégation est impérativement côté serveur sur la table complète.
- **N+1 pour l'aperçu conversations** : pour page_size=20, N+1 est acceptable en v0 ; si le volume grandit, utiliser un LEFT JOIN ou subquery.
- **golden.jsonl avec contexts hardcodés** : les contextes changent quand la KB évolue ; stocker seulement question+ground_truth et retriever au moment de l'éval.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Métriques RAG (faithfulness, relevancy, precision) | Prompts LLM maison | ragas.metrics.collections | Prompts calibrés, cohérence entre métriques, datasets de validation publiés |
| Client LLM structured output | JSON parsing manuel | llm_factory + instructor | Retry, schema validation Pydantic, gestion erreurs token |
| Pagination offset SQL | Logique Python sur liste complète | SQLAlchemy offset+limit + count | Cohérence, performances DB, évite load de toute la table |
| Agrégation stats | Calcul front sur liste paginée | SQL func.count + case() | Seule manière d'avoir un taux de résolution correct sur le total réel |

---

## Common Pitfalls

### Pitfall 1: RAGAS 0.4.3 dataset schema différent de 0.1/0.2
**What goes wrong:** Code copié de tutoriels 2023 utilise `question`/`answer`/`contexts`/`ground_truths` (schema 0.1/0.2). RAGAS 0.4.3 attend `user_input`/`response`/`retrieved_contexts`/`reference`.
**Why it happens:** La majorité des tutoriels web sont sur 0.1-0.2. Migration guide existe dans la doc.
**How to avoid:** Utiliser exclusivement `SingleTurnSample` + `EvaluationDataset` depuis `ragas` directement. Ne pas passer par `datasets.Dataset.from_dict()` avec les anciens noms.
**Warning signs:** `ValidationError` de Pydantic sur les champs au moment de `evaluate()`.

### Pitfall 2: llm_factory avec adapter="auto" et proxy LiteLLM
**What goes wrong:** `adapter="auto"` détecte OpenAI et utilise le client Instructor natif — peut échouer sur des modèles derrière LiteLLM qui ne supportent pas toutes les extensions Instructor.
**Why it happens:** Auto-detection basée sur le type de client, pas sur les capacités réelles du modèle.
**How to avoid:** Passer `adapter="litellm"` explicitement quand le client pointe sur un proxy LiteLLM.
**Warning signs:** `InstructorRetryException` ou erreurs 422 du proxy.

### Pitfall 3: base_url LiteLLM — chemin `/v1`
**What goes wrong:** `settings.LITELLM_BASE_URL = "http://litellm:4000"` → client OpenAI attend `base_url` sans `/v1` suffix si on passe directement, mais les modèles échouent.
**Why it happens:** Le SDK OpenAI Python appende `/chat/completions` à la `base_url`. LiteLLM expose ses endpoints sous `/v1/chat/completions`. Donc `base_url` doit inclure `/v1`.
**How to avoid:** Construire `f"{settings.LITELLM_BASE_URL}/v1"` systématiquement.
**Warning signs:** HTTP 404 ou connexion refusée lors de l'appel RAGAS.

### Pitfall 4: NullPool dans le runner eval
**What goes wrong:** Le runner eval appelle `async_session_factory` dans un contexte asyncio distinct (python -m src.eval) — le pool par défaut (AsyncAdaptedQueuePool) peut retenir des connexions.
**Why it happens:** Même pattern que le bug Windows pytest-asyncio — pool cleanup hors loop.
**How to avoid:** Dans `src/eval/__main__.py`, créer un engine `NullPool` explicite plutôt qu'utiliser la factory globale, ou `asyncio.run()` + cleanup propre.
**Warning signs:** Warnings `asyncpg` à la fin de l'eval, connexions non fermées.

### Pitfall 5: ContextPrecision sans `reference`
**What goes wrong:** `ContextPrecision` (variante avec référence) lève une erreur si `reference` est None dans le `SingleTurnSample`.
**Why it happens:** Deux variantes dans RAGAS 0.4.3 : `ContextPrecision` = `ContextPrecisionWithReference` (alias) ; `ContextUtilization` = sans reference.
**How to avoid:** golden.jsonl DOIT avoir un champ `ground_truth` non-null pour chaque ligne. Validator dans `dataset.py` rejette les lignes sans ground_truth.
**Warning signs:** `ValueError` ou scores NaN dans le rapport.

### Pitfall 6: evaluate() avec nest_asyncio dans un contexte async existant
**What goes wrong:** `evaluate()` (sync) appelle `nest_asyncio.apply()` — peut interférer avec la loop asyncio de FastAPI ou des tests pytest-asyncio.
**Why it happens:** `evaluate()` est conçu pour usage notebooks/scripts sync.
**How to avoid:** Le CLI `python -m src.eval` utilise `asyncio.run()` pour le collect_samples et appelle `evaluate()` dans le thread principal sync — pas de conflit. Ne jamais appeler `evaluate()` depuis un endpoint FastAPI.
**Warning signs:** `RuntimeError: This event loop is already running`.

### Pitfall 7: Borne page_size non vérifiée
**What goes wrong:** Un client malveillant envoie `page_size=100000` → charge toute la table.
**Why it happens:** Absence de borne supérieure sur le paramètre.
**How to avoid:** `PAGE_SIZE_MAX = 100` hardcodé dans le router ; `page_size = min(page_size, PAGE_SIZE_MAX)`.

---

## Code Examples

### Route mounting dans src/main.py

```python
# Ajouter dans create_app() après admin_inbox
from src.routers import admin_dashboard
app.include_router(admin_dashboard.router)
```

### Router skeleton (src/routers/admin_dashboard.py)

```python
from fastapi import APIRouter, Depends, Query
from src.routers.admin_auth import require_admin_key

router = APIRouter(
    prefix="/admin",
    tags=["dashboard"],
    dependencies=[Depends(require_admin_key)],
)

@router.get("/stats")
async def get_stats(period: str = Query("7d", pattern="^(7d|30d|all)$")) -> dict:
    ...

@router.get("/conversations")
async def list_conversations(
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict:
    ...
```

### src/eval/dataset.py

```python
import json
from pathlib import Path

def load_golden(path: Path) -> list[dict]:
    """Charge golden.jsonl → list[{question, ground_truth}]."""
    rows = []
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"golden.jsonl line {lineno}: {e}") from e
            if not row.get("question") or not row.get("ground_truth"):
                raise ValueError(f"golden.jsonl line {lineno}: 'question' et 'ground_truth' requis")
            rows.append(row)
    if not rows:
        raise ValueError(f"golden.jsonl est vide ou introuvable : {path}")
    return rows
```

### src/eval/report.py

```python
import json
from pathlib import Path

def write_report(result, path: Path) -> None:
    """Sérialise EvaluationResult RAGAS en JSON."""
    data = {
        "scores": result.to_pandas().to_dict(orient="records") if hasattr(result, "to_pandas") else {},
        "mean_scores": {k: float(v) for k, v in result.items() if isinstance(v, (int, float))},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def print_table(result) -> None:
    """Imprime les scores moyens en table ASCII."""
    print("\n=== RAGAS Evaluation Report ===")
    for metric_name, score in result.items():
        if isinstance(score, (int, float)):
            bar_len = int(float(score) * 20)
            bar = "█" * bar_len + "░" * (20 - bar_len)
            print(f"  {metric_name:<30} {float(score):.3f}  [{bar}]")
    print()
```

### src/eval/__main__.py

```python
"""CLI point d'entrée : python -m src.eval"""
import asyncio
import sys
from pathlib import Path

GOLDEN_PATH = Path("eval/golden.jsonl")
REPORT_PATH = Path("eval/report.json")


async def _collect():
    from src.eval.runner import collect_samples
    return await collect_samples(GOLDEN_PATH)


def main() -> None:
    print(f"[eval] Chargement golden dataset : {GOLDEN_PATH}")
    samples = asyncio.run(_collect())
    print(f"[eval] {len(samples)} échantillons collectés")

    from ragas import evaluate, EvaluationDataset
    from ragas.metrics.collections import Faithfulness, AnswerRelevancy, ContextPrecision
    from src.eval.runner import build_judge_llm, build_judge_embeddings

    llm = build_judge_llm()
    emb = build_judge_embeddings()

    dataset = EvaluationDataset(samples=samples)
    result = evaluate(
        dataset=dataset,
        metrics=[
            Faithfulness(llm=llm),
            AnswerRelevancy(llm=llm, embeddings=emb),
            ContextPrecision(llm=llm),
        ],
    )

    from src.eval.report import write_report, print_table
    write_report(result, REPORT_PATH)
    print_table(result)
    print(f"[eval] Rapport écrit : {REPORT_PATH}")


if __name__ == "__main__":
    main()
```

### React App.tsx extension (état view)

```tsx
// Minimal state-based routing — zero new deps
type View = "inbox" | "dashboard";

export function App(): React.ReactElement {
  const [view, setView] = useState<View>("inbox");
  const { state: inboxState, setAdminKey } = useInbox();
  // ...

  if (inboxState.phase === "auth") return <AuthPrompt onConfirm={setAdminKey} />;

  const adminKey = inboxState.phase !== "auth" ? inboxState.adminKey : "";

  return view === "inbox" ? (
    <InboxLayout setView={setView} /* ... */ />
  ) : (
    <DashboardView adminKey={adminKey} setView={setView} />
  );
}
```

### useDashboard.ts pattern

```tsx
// hooks/useDashboard.ts
import { useState, useEffect, useCallback } from "react";

export type Period = "7d" | "30d" | "all";
export type StatusFilter = "all" | "open" | "auto_sent" | "escalated" | "resolved";

export function useDashboard(adminKey: string) {
  const [period, setPeriod] = useState<Period>("7d");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [page, setPage] = useState(1);
  const [stats, setStats] = useState<StatsData | null>(null);
  const [conversations, setConversations] = useState<ConvsData | null>(null);
  const [statsLoading, setStatsLoading] = useState(false);
  const [convsLoading, setConvsLoading] = useState(false);
  const [statsError, setStatsError] = useState(false);
  const [convsError, setConvsError] = useState(false);

  // Reset page on filter/period change
  useEffect(() => { setPage(1); }, [statusFilter, period]);

  // Fetch stats
  useEffect(() => {
    setStatsLoading(true);
    setStatsError(false);
    fetch(`/admin/stats?period=${period}`, { headers: { "X-Admin-Key": adminKey } })
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(d => { setStats(d); setStatsLoading(false); })
      .catch(() => { setStatsError(true); setStatsLoading(false); });
  }, [adminKey, period]);

  // Fetch conversations
  useEffect(() => {
    setConvsLoading(true);
    setConvsError(false);
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (statusFilter !== "all") params.set("status", statusFilter);
    fetch(`/admin/conversations?${params}`, { headers: { "X-Admin-Key": adminKey } })
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(d => { setConversations(d); setConvsLoading(false); })
      .catch(() => { setConvsError(true); setConvsLoading(false); });
  }, [adminKey, period, statusFilter, page]);

  return { period, setPeriod, statusFilter, setStatusFilter, page, setPage,
           stats, statsLoading, statsError, conversations, convsLoading, convsError };
}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `from ragas.metrics import faithfulness` (instance) | `from ragas.metrics.collections import Faithfulness` (class) | RAGAS 0.4.0 | Instances remplacées par classes instanciables avec llm= param |
| `Dataset.from_dict({question, answer, contexts, ground_truths})` | `EvaluationDataset(samples=[SingleTurnSample(user_input, response, retrieved_contexts, reference)])` | RAGAS 0.4.0 | Schéma cassant — ground_truths (list) → reference (str) |
| `LangchainLLMWrapper(ChatOpenAI(...))` | `llm_factory(model, client=AsyncOpenAI(...), adapter="litellm")` | RAGAS 0.4.0 | LangchainLLMWrapper toujours fonctionnel avec DeprecationWarning dans 0.4.3 |
| `evaluate(dataset, metrics, llm=llm)` | `evaluate(dataset=dataset, metrics=metrics)` avec llm instancié dans chaque métrique | RAGAS 0.4.x | llm param de evaluate() toujours accepté mais les métriques prennent leur llm directement |

**Deprecated/outdated:**
- `from ragas.metrics import faithfulness` (instance singleton) : fonctionne via `__getattr__` mais émettra un warning ; n'instancie pas un llm spécifique.
- `LangchainLLMWrapper` directement : DeprecationHelper dans 0.4.3, sera supprimé en 1.0.

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Volumes v0 < 10k conversations — index sur (status, created_at) non nécessaire | Architecture Patterns / Pattern 1 | Si volumes > 100k, stats query lente ; créer migration 0006 avec index |
| A2 | Pagination offset (pas keyset) suffisante pour v0 | Architecture Patterns / Pattern 2 | Si skip pages > 1000, performance dégradée ; acceptable pour v0 |
| A3 | `adapter="litellm"` fonctionne avec le modèle `gpt-4o-mini` alias LiteLLM | Code Examples / RAGAS wiring | Si l'alias LiteLLM ne supporte pas l'API Instructor, utiliser LangchainLLMWrapper comme fallback |
| A4 | `settings.LITELLM_BASE_URL` expose une route `/v1/embeddings` compatible OpenAI | RAGAS wiring embeddings | Si Infinity n'est pas routé via LiteLLM pour les embeddings, créer un client direct vers RERANK_BASE_URL |
| A5 | `run_agent()` avec une nouvelle `conversation_id` UUID ne pollue pas la table conversations en éval | runner.py collect_samples | Si le `decide_node` insère des rows, les conversations eval apparaîtront dans le dashboard ; isoler avec un flag ou appeler uniquement `retrieve()` + `draft_node` sans `decide_node` |

---

## Open Questions

1. **run_agent() dans l'eval crée-t-il des Conversations en DB ?**
   - Ce qu'on sait : `decide_node` persiste le status dans `conversations` (Phase 4). Le runner eval appelle `run_agent()` qui invoque le graphe complet.
   - Lacune : Si `decide_node` insère/modifie la table conversations, les conversations eval (fake) apparaîtront dans le dashboard.
   - Recommandation : Appeler uniquement `retrieve()` + appeler directement `draft_node` (ou construire un graphe partiel), OU accepter les conversations eval et les filtrer par `channel="eval"`. Alternative la plus simple : créer les conversations avec `channel="eval"` et exclure ce channel dans les stats + liste dashboard.

2. **LiteLLM proxy en mode offline (env de dev sans GPU)**
   - Ce qu'on sait : LITELLM_BASE_URL pointe sur `http://litellm:4000` (Docker Compose).
   - Lacune : En dev local sans `docker compose up`, le CLI eval échoue sur la connexion LiteLLM.
   - Recommandation : Le CLI doit émettre un message clair si LITELLM_BASE_URL est inaccessible et sortir avec code d'erreur explicite. Documenter dans README que l'eval nécessite le stack Docker.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All | ✓ | 3.13.7 | — |
| ragas | EVAL-01 | Non installé (à ajouter en [eval]) | — | — |
| datasets | EVAL-01 | Non installé | — | Installé avec ragas |
| langchain-openai | EVAL-01 | Non installé | 1.3.0 disponible | Installé avec ragas |
| Postgres de test | Tests dashboard | ✓ (pattern établi Phase 1-5) | 15+ | — |
| LiteLLM proxy | Eval CLI (prod/docker) | Dans docker-compose | 4000 | Sans Docker : eval échoue explicitement |

**Missing dependencies with no fallback:**
- `ragas==0.4.3` + `langchain-openai` + `langchain-community` + `datasets>=4.0.0` : à ajouter dans `pyproject.toml` groupe optionnel `[eval]`.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio 0.24 |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` |
| Quick run command | `rtk pytest tests/test_router_admin_dashboard.py -x` |
| Full suite command | `rtk pytest --cov=src --cov-report=term-missing` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DASH-01 | GET /admin/conversations liste toutes les conversations (filtre + pagination) | integration (vrai Postgres) | `pytest tests/test_router_admin_dashboard.py::test_list_conversations -x` | ❌ Wave 0 |
| DASH-01 | GET /admin/conversations requiert X-Admin-Key | integration | `pytest tests/test_router_admin_dashboard.py::test_conversations_requires_key` | ❌ Wave 0 |
| DASH-01 | Filtre par status ne retourne que les conversations du bon status | integration (seed multi-status) | `pytest tests/test_router_admin_dashboard.py::test_conversations_filter_by_status` | ❌ Wave 0 |
| DASH-01 | page_size > 100 est cappé à 100 (DoS protection) | integration | `pytest tests/test_router_admin_dashboard.py::test_page_size_capped` | ❌ Wave 0 |
| DASH-02 | GET /admin/stats retourne resolution_rate + escalated_count + total | integration (seed conversations) | `pytest tests/test_router_admin_dashboard.py::test_stats_aggregation` | ❌ Wave 0 |
| DASH-02 | resolution_rate = (auto_sent+resolved)/total | integration (seed exact) | `pytest tests/test_router_admin_dashboard.py::test_resolution_rate_formula` | ❌ Wave 0 |
| DASH-02 | param period=7d filtre correctement par date | integration (seed avec dates variées) | `pytest tests/test_router_admin_dashboard.py::test_stats_period_7d` | ❌ Wave 0 |
| DASH-02 | period=all inclut tout | integration | `pytest tests/test_router_admin_dashboard.py::test_stats_period_all` | ❌ Wave 0 |
| EVAL-01 | load_golden() parse golden.jsonl correctement | unit (pas de LLM) | `pytest tests/eval/test_eval_dataset.py::test_load_golden_valid` | ❌ Wave 0 |
| EVAL-01 | load_golden() lève ValueError si question ou ground_truth absent | unit | `pytest tests/eval/test_eval_dataset.py::test_load_golden_missing_fields` | ❌ Wave 0 |
| EVAL-01 | eval runner produit un rapport JSON avec les 3 métriques | unit (mock metrics) | `pytest tests/eval/test_eval_runner.py::test_report_shape` | ❌ Wave 0 |
| EVAL-01 | CLI python -m src.eval s'exécute (smoke test avec mock LLM) | integration (mock HTTP) | `pytest tests/eval/test_eval_runner.py::test_cli_smoke` | ❌ Wave 0 |

### Sampling Rate

- **Par commit :** `rtk pytest tests/test_router_admin_dashboard.py tests/eval/ -x`
- **Par wave :** `rtk pytest --cov=src --cov-report=term-missing`
- **Phase gate :** Suite complète verte + couverture ≥ 80% avant `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `tests/test_router_admin_dashboard.py` — couvre DASH-01 + DASH-02
- [ ] `tests/eval/__init__.py` — package marker
- [ ] `tests/eval/test_eval_dataset.py` — couvre load_golden() validation
- [ ] `tests/eval/test_eval_runner.py` — couvre runner + report (mock metrics RAGAS)
- [ ] `eval/golden.jsonl` — fichier de données (pas un test mais nécessaire)

**Stratégie mock pour tests RAGAS sans LLM réel :**
```python
# Dans test_eval_runner.py — mock le score RAGAS sans appel réseau
from unittest.mock import AsyncMock, MagicMock
import pytest

@pytest.fixture
def mock_metrics():
    """Remplace les métriques RAGAS par des stubs qui retournent 0.8."""
    from ragas.metrics.result import MetricResult
    m = MagicMock()
    m.ascore = AsyncMock(return_value=MetricResult(result=0.8))
    return [m, m, m]

async def test_report_shape(mock_metrics, tmp_path):
    """Le rapport JSON contient les 3 métriques avec des scores numériques."""
    # Appeler le runner avec les mock_metrics
    # Vérifier la forme du JSON produit
    ...
```

---

## Security Domain

### Applicable ASVS Categories (ASVS L1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | oui | X-Admin-Key timing-safe (pattern existant `require_admin_key`) |
| V3 Session Management | non | Sans état, pas de session |
| V4 Access Control | oui | Tous les endpoints /admin/* protégés par `require_admin_key` |
| V5 Input Validation | oui | Query params validés par FastAPI/Pydantic (period pattern, page bounds) |
| V6 Cryptography | non | Pas de nouvelle crypto |

### Threat Model Phase 6

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Appel /admin/conversations sans clé | Spoofing | `Depends(require_admin_key)` timing-safe — même pattern Phase 5 |
| page_size=99999 → DoS | DoS | `page_size: int = Query(20, ge=1, le=100)` — FastAPI valide automatiquement |
| period="'; DROP TABLE" | Tampering | `Query(..., pattern="^(7d|30d|all)$")` — regex allowlist FastAPI |
| Stat PII leak (noms clients dans stats) | Info Disclosure | `/admin/stats` ne retourne que des compteurs agrégés — pas de contenu message |
| Eval CLI appel arbitraire fichier golden | Info Disclosure | `GOLDEN_PATH` hardcodé dans `__main__.py` — pas de paramètre path utilisateur |
| Eval CLI egress vers OpenAI direct | | `base_url` pointe uniquement sur `settings.LITELLM_BASE_URL` (local) — pas de fallback distant |

**Threat CRITIQUE absent :** Pas de nouvelle surface d'authentification à créer — `require_admin_key` est réutilisé à l'identique. Le seul vecteur nouveau est la validation des query params (déjà mitigée par FastAPI).

---

## File-Level Decomposition

### Backend (Plan 1 — Wave 1)

| Fichier | Action | Contenu |
|---------|--------|---------|
| `src/routers/admin_dashboard.py` | Créer | Router `GET /admin/stats` + `GET /admin/conversations` |
| `src/main.py` | Modifier | `include_router(admin_dashboard.router)` |
| `tests/test_router_admin_dashboard.py` | Créer | Tests RED→GREEN DASH-01/02 (vrai Postgres, seeds multi-status/date) |
| `tests/conftest.py` | Modifier | Patch `admin_dashboard.async_session_factory` avec NullPool (même pattern inbox) |

### Eval CLI (Plan 2 — Wave 2)

| Fichier | Action | Contenu |
|---------|--------|---------|
| `src/eval/__init__.py` | Créer | Vide |
| `src/eval/__main__.py` | Créer | Entry point CLI |
| `src/eval/runner.py` | Créer | `collect_samples()` + `build_judge_llm()` + `build_judge_embeddings()` |
| `src/eval/dataset.py` | Créer | `load_golden()` |
| `src/eval/report.py` | Créer | `write_report()` + `print_table()` |
| `eval/golden.jsonl` | Créer | ~10-15 Q FR sur topics KB (FAQ retours, CGV, compte, livraison, remboursement) |
| `pyproject.toml` | Modifier | Ajouter groupe `[eval]` avec ragas + deps |
| `tests/eval/__init__.py` | Créer | Vide |
| `tests/eval/test_eval_dataset.py` | Créer | Tests unit load_golden() |
| `tests/eval/test_eval_runner.py` | Créer | Tests mock RAGAS runner + report shape |

### Frontend Dashboard (Plan 3 — Wave 3)

| Fichier | Action | Contenu |
|---------|--------|---------|
| `frontend/inbox/src/App.tsx` | Modifier | Ajouter state `view: "inbox" | "dashboard"` |
| `frontend/inbox/src/components/StatusBadge.tsx` | Modifier | Étendre union + LABELS pour `auto_sent` |
| `frontend/inbox/src/components/DashboardLayout.tsx` | Créer | Nav tabs + content wrapper |
| `frontend/inbox/src/components/StatCard.tsx` | Créer | KPI card |
| `frontend/inbox/src/components/PeriodSelector.tsx` | Créer | 7j/30j/Tout toggle |
| `frontend/inbox/src/components/ConversationsTable.tsx` | Créer | Table + filtres + pagination |
| `frontend/inbox/src/hooks/useDashboard.ts` | Créer | Fetch stats + conversations + état |
| `frontend/inbox/src/styles/dashboard.css` | Créer | Layout dashboard (pas de re-déclaration tokens) |

---

## Wave / Plan Split Recommandé

```
Wave 1 — Backend API (DASH-01, DASH-02)
  Plan 06-01: admin_dashboard router RED→GREEN (stats + conversations endpoints)
  Tasks: 
    T1: Tests RED (test_router_admin_dashboard.py + conftest patch)
    T2: Implémenter admin_dashboard.py + monter dans main.py
    T3: Vérifier couverture ≥ 80% sur le router

Wave 2 — Eval CLI (EVAL-01)
  Plan 06-02: src/eval/ CLI + golden dataset
  Tasks:
    T1: Tests RED (test_eval_dataset.py + test_eval_runner.py avec mock)
    T2: Implémenter src/eval/ (dataset + runner + report + __main__)
    T3: Créer eval/golden.jsonl (~12 Q FR) + ajouter [eval] pyproject

Wave 3 — Frontend Dashboard (DASH-01, DASH-02 UX)
  Plan 06-03: React dashboard SPA
  Tasks:
    T1: Étendre StatusBadge + App.tsx view state
    T2: useDashboard.ts hook
    T3: DashboardLayout + StatCard + PeriodSelector + ConversationsTable + dashboard.css
```

---

## Sources

### Primary (HIGH confidence)
- `ragas-0.4.3-py3-none-any.whl` — inspection directe du wheel : METADATA deps, `ragas/metrics/__init__.py`, `ragas/metrics/collections/__init__.py`, `ragas/llms/__init__.py`, `ragas/embeddings/__init__.py`, `ragas/__init__.py`, `ragas/evaluation.py` [VERIFIED: wheel inspection 2026-06-11]
- `pip index versions ragas` — version 0.4.3 confirmée [VERIFIED: PyPI registry 2026-06-11]
- Codebase `src/routers/admin_inbox.py`, `src/routers/admin_auth.py`, `tests/conftest.py`, `src/config.py`, `src/models/conversation.py`, `frontend/inbox/src/App.tsx` — patterns établis [VERIFIED: codebase read]

### Secondary (MEDIUM confidence)
- [docs.ragas.io/en/stable/getstarted/rag_eval/](https://docs.ragas.io/en/stable/getstarted/rag_eval/) — API evaluate() + LangchainLLMWrapper pattern
- [docs.ragas.io/en/stable/howtos/migrations/migrate_from_v03_to_v04/](https://docs.ragas.io/en/stable/howtos/migrations/migrate_from_v03_to_v04/) — breaking changes dataset schema
- [docs.ragas.io/en/latest/howtos/llm-adapters/](https://docs.ragas.io/en/latest/howtos/llm-adapters/) — llm_factory + litellm adapter

### Tertiary (LOW confidence)
- A5 (run_agent dans eval crée des Conversations) — déduit de la lecture de Phase 4 `decide_node` mais non simulé

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions vérifiées PyPI + wheel inspection
- Architecture: HIGH — patterns directement issus du codebase existant
- RAGAS wiring: MEDIUM — API vérifiée dans wheel, wiring LiteLLM testé en documentation

**Research date:** 2026-06-11
**Valid until:** 2026-07-11 (RAGAS publie fréquemment — vérifier si une 0.4.4+ sort avant planification)
