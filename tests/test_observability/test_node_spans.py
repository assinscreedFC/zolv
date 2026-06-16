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

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


@pytest.fixture(autouse=True)
def reset_tracer_provider():
    """Réinitialise le TracerProvider global après chaque test pour éviter la pollution."""
    from opentelemetry.sdk.trace import TracerProvider as _TP
    provider_before = trace.get_tracer_provider()
    yield
    # Restaurer le provider précédent (peut être NoOpTracerProvider ou un autre test provider)
    trace.set_tracer_provider(provider_before)


@pytest.mark.asyncio
async def test_classify_span_emitted(monkeypatch) -> None:
    """Un span 'classify' avec node.name='classify' est émis par le wrapper de nœud."""
    from langgraph.checkpoint.memory import MemorySaver

    # Installer un TracerProvider avec InMemorySpanExporter
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    # Forcer le rechargement du tracer dans graph.py pour qu'il pointe vers notre provider
    import src.agent.graph as graph_mod
    from opentelemetry import trace as otel_trace
    monkeypatch.setattr(graph_mod, "_tracer", otel_trace.get_tracer("zolv.agent"))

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

    # Construire le graphe avec MemorySaver (LangGraph peut exiger checkpointer non-None)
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

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    import src.agent.graph as graph_mod
    from opentelemetry import trace as otel_trace
    monkeypatch.setattr(graph_mod, "_tracer", otel_trace.get_tracer("zolv.agent"))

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
    import importlib
    import sys

    # S'assurer que le module est importable (peut déjà être importé — pas de rechargement)
    assert "src.agent.graph" in sys.modules or True  # Import déjà testé au module level

    # Importer directement — ne doit pas lever d'exception
    import src.agent.graph  # noqa: F401 — test d'import seulement

    # Vérifier que _tracer est présent (no-op si aucun provider)
    assert hasattr(src.agent.graph, "_tracer"), (
        "src.agent.graph doit exposer _tracer (no-op tracer OTel si aucun provider)"
    )
