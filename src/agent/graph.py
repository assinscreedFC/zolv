"""Graphe LangGraph 5 nœuds — boucle agent principale (AGENT-02).

Câble : START → classify → (smalltalk ? decide : retrieve) → draft → guardrail → decide → END.
Court-circuit smalltalk : intent='smalltalk' saute retrieve/draft/guardrail et va directement
à decide (pas de réponse KB possible).

Signature autoritative : build_graph(checkpointer, session=None).
session est injectée dans retrieve_node et decide_node via functools.partial
quand fournie (cas run_agent). Quand None (cas tests unitaires graph), les nœuds
sont enregistrés via des wrappers qui délèguent au module-attribute (patchable par pytest).
"""
from __future__ import annotations

import functools
from typing import TYPE_CHECKING

from langgraph.graph import END, START, StateGraph
from opentelemetry import trace as _otel_trace

import src.agent.nodes.classify as _classify_mod
import src.agent.nodes.decide as _decide_mod
import src.agent.nodes.draft as _draft_mod
import src.agent.nodes.guardrail as _guardrail_mod
import src.agent.nodes.retrieve as _retrieve_mod
from src.agent.state import AgentState

if TYPE_CHECKING:
    from langgraph.graph.state import CompiledStateGraph
    from sqlalchemy.ext.asyncio import AsyncSession

# Tracer module-level — retourne un no-op tracer si aucun provider configuré
# (import sûr sans le groupe [obs], OBS-01)
_tracer = _otel_trace.get_tracer("zolv.agent")


def route_after_classify(state: AgentState) -> str:
    """Court-circuit routing post-classify.

    Returns:
        "decide" si intent == "smalltalk" (pas de réponse KB),
        "retrieve" pour tout autre intent (kb_question, order_status, return, other).
    """
    if state.get("intent") == "smalltalk":
        return "decide"
    return "retrieve"


def build_graph(
    checkpointer,
    session: "AsyncSession | None" = None,
) -> "CompiledStateGraph":
    """Construit et compile le StateGraph LangGraph à 5 nœuds.

    Args:
        checkpointer: AsyncPostgresSaver — persiste l'état (AGENT-04).
        session: AsyncSession SQLAlchemy. Si fournie, injectée via functools.partial
            dans retrieve_node et decide_node. Si None, les nœuds sont enregistrés
            via des wrappers transparents (patchables par pytest — tests unitaires).

    Returns:
        CompiledStateGraph prêt à ainvoke.
    """
    builder = StateGraph(AgentState)

    # classify — pas de session nécessaire
    # Wrapper instrumenté : span OTel + patchabilité pytest (module-attribute au moment invocation).
    async def _classify_wrapper(state: AgentState) -> dict:
        with _tracer.start_as_current_span("classify") as span:
            span.set_attribute("node.name", "classify")
            result = await _classify_mod.classify_node(state)
            if isinstance(result, dict) and result.get("intent"):
                span.set_attribute("agent.intent", result["intent"])
            return result

    builder.add_node("classify", _classify_wrapper)

    # retrieve — session injectée via wrapper instrumenté (ou wrapper transparent si None)
    if session is not None:
        async def _retrieve_wrapper_s(state: AgentState) -> dict:
            with _tracer.start_as_current_span("retrieve") as span:
                span.set_attribute("node.name", "retrieve")
                return await _retrieve_mod.retrieve_node(state, session=session)

        builder.add_node("retrieve", _retrieve_wrapper_s)
    else:
        async def _retrieve_wrapper(state: AgentState) -> dict:
            with _tracer.start_as_current_span("retrieve") as span:
                span.set_attribute("node.name", "retrieve")
                return await _retrieve_mod.retrieve_node(state)

        builder.add_node("retrieve", _retrieve_wrapper)

    # draft — pas de session nécessaire
    async def _draft_wrapper(state: AgentState) -> dict:
        with _tracer.start_as_current_span("draft") as span:
            span.set_attribute("node.name", "draft")
            return await _draft_mod.draft_node(state)

    builder.add_node("draft", _draft_wrapper)

    # guardrail — pas de session nécessaire
    async def _guardrail_wrapper(state: AgentState) -> dict:
        with _tracer.start_as_current_span("guardrail") as span:
            span.set_attribute("node.name", "guardrail")
            return await _guardrail_mod.guardrail_node(state)

    builder.add_node("guardrail", _guardrail_wrapper)

    # decide — session injectée via wrapper instrumenté (ou wrapper transparent si None)
    if session is not None:
        async def _decide_wrapper_s(state: AgentState) -> dict:
            with _tracer.start_as_current_span("decide") as span:
                span.set_attribute("node.name", "decide")
                return await _decide_mod.decide_node(state, session=session)

        builder.add_node("decide", _decide_wrapper_s)
    else:
        async def _decide_wrapper(state: AgentState) -> dict:
            with _tracer.start_as_current_span("decide") as span:
                span.set_attribute("node.name", "decide")
                return await _decide_mod.decide_node(state)

        builder.add_node("decide", _decide_wrapper)

    # Edges
    builder.add_edge(START, "classify")

    # Routing conditionnel post-classify (AGENT-02)
    builder.add_conditional_edges(
        "classify",
        route_after_classify,
        {"retrieve": "retrieve", "decide": "decide"},
    )

    builder.add_edge("retrieve", "draft")
    builder.add_edge("draft", "guardrail")
    builder.add_edge("guardrail", "decide")
    builder.add_edge("decide", END)

    return builder.compile(checkpointer=checkpointer)
