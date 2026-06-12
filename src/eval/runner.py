"""Runner d'éval RAGAS offline (EVAL-01).

collect_samples()        — Pour chaque question golden : retrieve + run_agent → SingleTurnSample.
build_judge_llm()        — Construit le juge LLM RAGAS via LiteLLM (souverain, zéro egress).
build_judge_embeddings() — Construit les embeddings RAGAS via LiteLLM/Infinity.

DESIGN : Les imports RAGAS sont LAZY (à l'intérieur des fonctions) pour que ce module
soit importable sans le groupe optionnel [eval] dans l'image de production.

SÉCURITÉ :
- T-06-08 : channel="eval" sur toutes les conversations créées ici.
- T-06-09 : base_url construit uniquement depuis settings.LITELLM_BASE_URL + "/v1" —
            adapter="litellm" explicite, aucun fallback OpenAI distant.
- T-06-11 : aucun log des questions ni des drafts (PII potentiel).
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from src.config import settings
from src.db import async_session_factory
from src.eval.dataset import load_golden
from src.models.conversation import Conversation

# ---------------------------------------------------------------------------
# Références patchables pour les tests (monkeypatch sans importer ragas)
# ---------------------------------------------------------------------------

# Ces "slots" sont surchargés par monkeypatch dans les tests.
# En production ils sont None — chaque fonction les résout à la demande (lazy).

_AsyncOpenAI_cls: Any = None
_llm_factory: Any = None
_OpenAIEmbeddings_cls: Any = None
_SingleTurnSample_cls: Any = None

# Références aux fonctions pipeline/agent — patchables en tests
_retrieve: Any = None
_run_agent: Any = None


def _get_async_openai():
    global _AsyncOpenAI_cls
    if _AsyncOpenAI_cls is None:
        from openai import AsyncOpenAI
        _AsyncOpenAI_cls = AsyncOpenAI
    return _AsyncOpenAI_cls


def _get_llm_factory():
    global _llm_factory
    if _llm_factory is None:
        # ChatOpenAI (langchain_openai) — compatible avec ragas legacy via LangchainLLM
        # ragas.evaluate() accepte LangchainLLM et le wrap avec LangchainLLMWrapper (BaseRagasLLM).
        # llm_factory(adapter="litellm") retourne InstructorBaseRagasLLM qui passe response_model
        # à AsyncCompletions.create() — non supporté par le proxy LiteLLM.
        from langchain_openai import ChatOpenAI
        _llm_factory = ChatOpenAI
    return _llm_factory


def _get_openai_embeddings():
    global _OpenAIEmbeddings_cls
    if _OpenAIEmbeddings_cls is None:
        # langchain_openai.OpenAIEmbeddings — compatible via LangchainEmbeddingsWrapper
        from langchain_openai import OpenAIEmbeddings
        _OpenAIEmbeddings_cls = OpenAIEmbeddings
    return _OpenAIEmbeddings_cls


def _get_single_turn_sample():
    global _SingleTurnSample_cls
    if _SingleTurnSample_cls is None:
        from ragas import SingleTurnSample
        _SingleTurnSample_cls = SingleTurnSample
    return _SingleTurnSample_cls


def _get_retrieve():
    global _retrieve
    if _retrieve is None:
        from src.rag.pipeline import retrieve
        _retrieve = retrieve
    return _retrieve


def _get_run_agent():
    global _run_agent
    if _run_agent is None:
        from src.agent.runner import run_agent
        _run_agent = run_agent
    return _run_agent


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------


def build_judge_llm() -> Any:
    """Construit le juge LLM RAGAS pointant sur LiteLLM proxy (souverain, zéro egress).

    Retourne un ChatOpenAI (LangchainLLM) — ragas.evaluate() le wrap avec
    LangchainLLMWrapper (BaseRagasLLM) et l'assigne aux métriques legacy.
    base_url = settings.LITELLM_BASE_URL + "/v1" (Pitfall 3 RESEARCH).
    """
    ChatOpenAI = _get_llm_factory()
    return ChatOpenAI(
        model=settings.DRAFT_MODEL,
        api_key=settings.LITELLM_MASTER_KEY,
        base_url=f"{settings.LITELLM_BASE_URL}/v1",
    )


def build_judge_embeddings() -> Any:
    """Construit les embeddings RAGAS pointant sur LiteLLM/Infinity (souverain, zéro egress).

    Retourne un OpenAIEmbeddings (LangchainEmbeddings) — ragas.evaluate() le wrap avec
    LangchainEmbeddingsWrapper.
    tiktoken_enabled=False : envoie le texte brut — Infinity/bge-m3 ne supporte pas les
    listes de token IDs que langchain produit par défaut via tiktoken.
    """
    OpenAIEmbeddings = _get_openai_embeddings()
    return OpenAIEmbeddings(
        model=settings.EMBED_MODEL,
        api_key=settings.LITELLM_MASTER_KEY,
        openai_api_base=f"{settings.LITELLM_BASE_URL}/v1",
        tiktoken_enabled=False,
        check_embedding_ctx_length=False,
    )


async def collect_samples(golden_path: Path) -> list:
    """Charge le golden dataset et collecte les échantillons pour l'éval RAGAS.

    Pour CHAQUE question :
    - Ouvre une SESSION PROPRE (isolation transactionnelle — run_agent peut commit/rollback).
    - Crée une Conversation(channel="eval") — isolée du dashboard (T-06-08, Plan 01 filter).
    - Appelle retrieve() pour les contextes, puis run_agent() pour la réponse.
    - Ne logue NI la question NI le draft (T-06-11 — PII potentiel).

    Args:
        golden_path: Chemin vers eval/golden.jsonl.

    Returns:
        list[SingleTurnSample] — un échantillon par ligne du golden dataset.
    """
    SingleTurnSample = _get_single_turn_sample()
    retrieve = _get_retrieve()
    run_agent = _get_run_agent()

    rows = load_golden(golden_path)
    samples = []

    for row in rows:
        # Une session PAR QUESTION — isolation transactionnelle obligatoire
        # (run_agent via decide_node peut commit/rollback — RESEARCH A5/Pitfall 4)
        async with async_session_factory() as session:
            conv = Conversation(
                id=uuid.uuid4(),
                status="open",
                channel="eval",  # T-06-08 — filtré par dashboard Plan 01
            )
            session.add(conv)
            await session.flush()  # La row DOIT exister avant run_agent (sinon UPDATE no-op)

            passages = await retrieve(session, row["question"])
            contexts = [p.text for p in passages]

            result = await run_agent(row["question"], conv.id, session)
            await session.commit()

        samples.append(
            SingleTurnSample(
                user_input=row["question"],
                response=result.get("draft") or "",
                retrieved_contexts=contexts,
                reference=row["ground_truth"],
            )
        )

    return samples


def run_eval(samples: list) -> Any:
    """Construit un EvaluationDataset RAGAS et lance l'évaluation.

    NOTE : evaluate() est synchrone (sync CLI) — ne pas appeler depuis async
    (Pitfall 6 RESEARCH — nest_asyncio interférerait avec une loop existante).

    Args:
        samples: list[SingleTurnSample] produits par collect_samples().

    Returns:
        EvaluationResult RAGAS exposant .to_pandas() et .items().
    """
    from ragas import evaluate, EvaluationDataset
    # Utiliser les classes legacy (ragas.metrics.base.Metric) — ragas 0.4.3
    # ragas.evaluate() vérifie isinstance(m, Metric) de l'ancienne API ;
    # ragas.metrics.collections hérite de BaseMetric (nouvelle API), incompatible.
    from ragas.metrics._faithfulness import Faithfulness
    from ragas.metrics._answer_relevance import AnswerRelevancy
    from ragas.metrics._context_precision import ContextPrecision

    judge_llm = build_judge_llm()
    judge_embeddings = build_judge_embeddings()

    dataset = EvaluationDataset(samples=samples)
    return evaluate(
        dataset=dataset,
        metrics=[Faithfulness(), AnswerRelevancy(), ContextPrecision()],
        llm=judge_llm,
        embeddings=judge_embeddings,
    )
