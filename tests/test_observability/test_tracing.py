"""Tests OBS-01 — callback LiteLLM injecte tokens/coût dans le span courant.

Vérifie que :
- register_litellm_callbacks() appende (jamais n'écrase) litellm.success_callback
- _litellm_success_callback() injecte gen_ai.usage.input_tokens/output_tokens dans le span actif
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

opentelemetry = pytest.importorskip(
    "opentelemetry",
    reason="opentelemetry-sdk non installé — installer le groupe [obs]",
)
litellm = pytest.importorskip(
    "litellm",
    reason="litellm non installé",
)

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import src.observability as obs_mod
from src.observability import register_litellm_callbacks


def test_litellm_callback_appends_not_overwrites() -> None:
    """register_litellm_callbacks() appende le callback — ne détruit pas les callbacks pré-existants."""
    import litellm as _litellm

    # Sauvegarder l'état initial
    original_callbacks = list(_litellm.success_callback)

    # Ajouter un callback fictif pré-existant
    fake_callback = lambda *a, **kw: None
    _litellm.success_callback = [fake_callback]

    try:
        register_litellm_callbacks()

        # Le callback pré-existant doit toujours être présent (APPEND, pas assign)
        assert fake_callback in _litellm.success_callback, (
            "register_litellm_callbacks() a écrasé un callback pré-existant (Pitfall 4)"
        )
        # Le callback observabilité doit aussi être présent
        assert obs_mod._litellm_success_callback in _litellm.success_callback, (
            "_litellm_success_callback absent après register_litellm_callbacks()"
        )
    finally:
        # Restaurer l'état
        _litellm.success_callback = original_callbacks


def test_callback_sets_token_attributes() -> None:
    """_litellm_success_callback injecte input_tokens/output_tokens dans le span actif."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")

    # Mock completion_response avec usage
    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 10
    mock_usage.completion_tokens = 5

    mock_completion = MagicMock()
    mock_completion.usage = mock_usage
    mock_completion._hidden_params = {"response_cost": 0.0002}

    with tracer.start_as_current_span("llm-call") as span:
        # Forcer le tracer provider courant pour que get_current_span() fonctionne
        trace.set_tracer_provider(provider)
        obs_mod._litellm_success_callback(
            kwargs={},
            completion_response=mock_completion,
            start_time=None,
            end_time=None,
        )

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    attrs = spans[0].attributes

    assert attrs.get("gen_ai.usage.input_tokens") == 10, (
        f"gen_ai.usage.input_tokens attendu 10, obtenu {attrs.get('gen_ai.usage.input_tokens')}"
    )
    assert attrs.get("gen_ai.usage.output_tokens") == 5, (
        f"gen_ai.usage.output_tokens attendu 5, obtenu {attrs.get('gen_ai.usage.output_tokens')}"
    )
