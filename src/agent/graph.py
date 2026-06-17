"""Graphe LangGraph 5 nœuds — boucle agent principale (AGENT-02).

Câble : START → classify → (smalltalk ? decide : retrieve) → draft → guardrail → decide → END.
Court-circuit smalltalk : intent='smalltalk' saute retrieve/draft/guardrail et va directement
à decide (pas de réponse KB possible).

Signature autoritative : build_graph(checkpointer, session=None).
session est injectée dans retrieve_node et decide_node via un lambda
quand fournie (cas run_agent). Quand None (cas tests unitaires graph), les nœuds
sont enregistrés via des wrappers qui délèguent au module-attribute (patchable par pytest).
"""
from __future__ import annotations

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
        session: AsyncSession SQLAlchemy. Si fournie, injectée via un lambda
            dans retrieve_node et decide_node. Si None, les nœuds sont enregistrés
            via des wrappers transparents (patchables par pytest — tests unitaires).

    Returns:
        CompiledStateGraph prêt à ainvoke.
    """
    builder = StateGraph(AgentState)

    def _instrument(name: str, fn):
        """Enveloppe un node dans un span OTel (node.name).

        fn est résolu à l'invocation via module-attribute (patchable par pytest).
        """
        async def _wrapper(state: AgentState) -> dict:
            with _tracer.start_as_current_span(name) as span:
                span.set_attribute("node.name", name)
                return await fn(state)

        return _wrapper

    # classify — span enrichi de agent.intent (seul cas spécial).
    async def _classify_wrapper(state: AgentState) -> dict:
        with _tracer.start_as_current_span("classify") as span:
            span.set_attribute("node.name", "classify")
            result = await _classify_mod.classify_node(state)
            if isinstance(result, dict) and result.get("intent"):
                span.set_attribute("agent.intent", result["intent"])
            return result

    builder.add_node("classify", _classify_wrapper)

    # retrieve / decide — session injectée via partial quand fournie (cas run_agent),
    # sinon délégation transparente au module-attribute (tests unitaires).
    retrieve_fn = (
        (lambda state: _retrieve_mod.retrieve_node(state, session=session))
        if session is not None
        else (lambda state: _retrieve_mod.retrieve_node(state))
    )
    decide_fn = (
        (lambda state: _decide_mod.decide_node(state, session=session))
        if session is not None
        else (lambda state: _decide_mod.decide_node(state))
    )

    builder.add_node("retrieve", _instrument("retrieve", retrieve_fn))
    builder.add_node("draft", _instrument("draft", lambda state: _draft_mod.draft_node(state)))
    builder.add_node("guardrail", _instrument("guardrail", lambda state: _guardrail_mod.guardrail_node(state)))
    builder.add_node("decide", _instrument("decide", decide_fn))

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
