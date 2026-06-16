"""Tests OBS-01 — chaque nœud du graphe LangGraph émet un span nommé avec node.name.

Vérifie que :
- test_classify_span_emitted : un span "classify" avec node.name="classify" est émis
- test_all_five_nodes_named : les spans couvrent classify + decide (chemin court smalltalk)
- test_graph_import_without_obs : import src.agent.graph réussit sans TracerProvider configuré
"""
from __future__ import annotations

import pytest
from uuid import uuid4

opentelemetry = pytest.importorskip(
    "opentelemetry",
    reason="opentelemetry-sdk non installé — installer le groupe [obs]",
)

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


def _make_tracer_with_exporter():
    """Crée un TracerProvider isolé avec InMemorySpanExporter.

    Contourne la restriction OTel 'set_tracer_provider une seule fois par process'
    en utilisant directement provider.get_tracer() plutôt que le provider global.
    """
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("zolv.agent")
    return tracer, exporter


@pytest.mark.asyncio
async def test_classify_span_emitted(monkeypatch) -> None:
    """Un span 'classify' avec node.name='classify' est émis par le wrapper de nœud."""
    from langgraph.checkpoint.memory import MemorySaver

    # Tracer isolé — évite la restriction 'set_tracer_provider une seule fois par process'
    tracer, exporter = _make_tracer_with_exporter()

    # Injecter le tracer isolé directement dans graph_mod._tracer
    import src.agent.graph as graph_mod
    monkeypatch.setattr(graph_mod, "_tracer", tracer)

    # Monkeypatcher classify_node — retourne smalltalk pour court-circuiter retrieve/draft/guardrail
    import src.agent.nodes.classify as classify_mod
    async def _fake_classify(state):
        return {"intent": "smalltalk"}
    monkeypatch.setattr(classify_mod, "classify_node", _fake_classify)

    # Monkeypatcher decide_node — retourne escalate
    import src.agent.nodes.decide as decide_mod
    async def _fake_decide(state):
        return {"decision": "escalate", "draft": "bonjour!"}
    monkeypatch.setattr(decide_mod, "decide_node", _fake_decide)

    # Construire le graphe avec MemorySaver
    checkpointer = MemorySaver()
    graph = graph_mod.build_graph(checkpointer=checkpointer, session=None)

    # Invoquer le graphe
    config = {"configurable": {"thread_id": str(uuid4())}}
    await graph.ainvoke(
        {"message": "bonjour", "conversation_id": str(uuid4())},
        config=config,
    )

    spans = exporter.get_finished_spans()
    span_names = [s.name for s in spans]

    # Assert : un span "classify" doit exister
    assert any(s.name == "classify" for s in spans), (
        f"Aucun span 'classify' émis. Spans trouvés : {span_names}"
    )

    # Assert : le span classify porte l'attribut node.name == "classify"
    classify_spans = [s for s in spans if s.name == "classify"]
    assert classify_spans, "Aucun span nommé 'classify' trouvé"
    assert classify_spans[0].attributes.get("node.name") == "classify", (
        f"node.name manquant ou incorrect sur le span classify : "
        f"{classify_spans[0].attributes}"
    )


@pytest.mark.asyncio
async def test_all_five_nodes_named(monkeypatch) -> None:
    """Les spans couvrent classify + decide pour le chemin smalltalk (court-circuit).

    Utilise des stubs légers pour tous les nœuds — aucune dépendance DB/LLM.
    """
    from langgraph.checkpoint.memory import MemorySaver

    tracer, exporter = _make_tracer_with_exporter()

    import src.agent.graph as graph_mod
    monkeypatch.setattr(graph_mod, "_tracer", tracer)

    # Stubs pour tous les nœuds
    import src.agent.nodes.classify as classify_mod
    import src.agent.nodes.decide as decide_mod
    import src.agent.nodes.retrieve as retrieve_mod
    import src.agent.nodes.draft as draft_mod
    import src.agent.nodes.guardrail as guardrail_mod

    async def _stub_classify(state):
        return {"intent": "smalltalk"}

    async def _stub_decide(state):
        return {"decision": "escalate", "draft": "stub"}

    async def _stub_retrieve(state):
        return {"passages": []}

    async def _stub_draft(state):
        return {"draft": "stub draft"}

    async def _stub_guardrail(state):
        return {"guardrail_passed": True}

    monkeypatch.setattr(classify_mod, "classify_node", _stub_classify)
    monkeypatch.setattr(decide_mod, "decide_node", _stub_decide)
    monkeypatch.setattr(retrieve_mod, "retrieve_node", _stub_retrieve)
    monkeypatch.setattr(draft_mod, "draft_node", _stub_draft)
    monkeypatch.setattr(guardrail_mod, "guardrail_node", _stub_guardrail)

    checkpointer = MemorySaver()
    graph = graph_mod.build_graph(checkpointer=checkpointer, session=None)

    config = {"configurable": {"thread_id": str(uuid4())}}
    await graph.ainvoke(
        {"message": "bonjour", "conversation_id": str(uuid4())},
        config=config,
    )

    spans = exporter.get_finished_spans()
    span_names = {s.name for s in spans}

    # Chemin smalltalk : classify → decide (retrieve/draft/guardrail skippés)
    assert "classify" in span_names, f"Span 'classify' manquant. Trouvés : {span_names}"
    assert "decide" in span_names, f"Span 'decide' manquant. Trouvés : {span_names}"

    # Vérifier que les spans ont l'attribut node.name
    for expected_node in ("classify", "decide"):
        node_spans = [s for s in spans if s.name == expected_node]
        assert node_spans, f"Aucun span nommé '{expected_node}'"
        assert node_spans[0].attributes.get("node.name") == expected_node, (
            f"node.name manquant ou incorrect sur le span '{expected_node}' : "
            f"{node_spans[0].attributes}"
        )


def test_graph_import_without_obs() -> None:
    """import src.agent.graph réussit sans TracerProvider configuré (no-op tracer)."""
    import src.agent.graph  # noqa: F401 — test d'import seulement

    # Vérifier que _tracer est présent (no-op si aucun provider)
    assert hasattr(src.agent.graph, "_tracer"), (
        "src.agent.graph doit exposer _tracer (no-op tracer OTel si aucun provider)"
    )
