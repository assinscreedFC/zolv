"""Tests OBS-02 — PIIScrubSpanProcessor redacte la PII avant export.

Utilise InMemorySpanExporter + SimpleSpanProcessor pour vérifier que les
attributs sensibles sont remplacés par des placeholders avant d'atteindre
l'exporteur. Le scrubber PIIScrubSpanProcessor est placé EN PREMIER dans
la chaîne, avant SimpleSpanProcessor(exporter).
"""
from __future__ import annotations

import pytest

opentelemetry = pytest.importorskip(
    "opentelemetry",
    reason="opentelemetry-sdk non installé — installer le groupe [obs]",
)


from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src.observability import PIIScrubSpanProcessor


def _make_provider_with_scrubber() -> tuple[TracerProvider, InMemorySpanExporter]:
    """Crée un TracerProvider avec PIIScrubSpanProcessor EN PREMIER puis l'exporter en mémoire."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    # Scrubber d'abord — aucun exporteur en aval ne voit de PII brute (OBS-02)
    provider.add_span_processor(PIIScrubSpanProcessor())
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def test_email_scrubbed_before_export() -> None:
    """Un attribut input.value contenant un email → exporté avec [EMAIL], jamais l'adresse brute."""
    provider, exporter = _make_provider_with_scrubber()
    tracer = provider.get_tracer("test")

    with tracer.start_as_current_span("test-span") as span:
        span.set_attribute("input.value", "Mon email est jean@example.com")

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    val = spans[0].attributes.get("input.value", "")
    assert "jean@example.com" not in val, f"PII brute trouvée dans l'attribut exporté: {val!r}"
    assert "[EMAIL]" in val, f"Placeholder [EMAIL] absent de l'attribut exporté: {val!r}"


def test_order_id_scrubbed() -> None:
    """Un attribut contenant un numéro de commande CMD* → exporté avec [ORDER_ID]."""
    provider, exporter = _make_provider_with_scrubber()
    tracer = provider.get_tracer("test")

    with tracer.start_as_current_span("test-span") as span:
        span.set_attribute("input.value", "commande CMD123456")

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    val = spans[0].attributes.get("input.value", "")
    assert "CMD123456" not in val, f"PII brute (ORDER_ID) trouvée dans l'attribut exporté: {val!r}"
    assert "[ORDER_ID]" in val, f"Placeholder [ORDER_ID] absent de l'attribut exporté: {val!r}"


def test_attributes_mutability_smoke() -> None:
    """Hypothèse A1 : ReadableSpan._attributes est mutable dans on_end().

    Si cette hypothèse est fausse (AttributeError), le test documente explicitement
    le problème et indique qu'il faut basculer vers un scrub au niveau exporter.
    """
    provider, exporter = _make_provider_with_scrubber()
    tracer = provider.get_tracer("test")

    with tracer.start_as_current_span("smoke-span") as span:
        span.set_attribute("input.value", "test jean@example.com")

    spans = exporter.get_finished_spans()
    assert len(spans) == 1, "Aucun span exporté — le provider ne collecte pas les spans"

    val = spans[0].attributes.get("input.value", "")
    # Si le scrubber a pu muter _attributes, l'email est remplacé.
    # Si _attributes est immutable, l'email brut sera toujours présent —
    # le test échoue explicitement avec un message orienté vers le fallback.
    assert "jean@example.com" not in val, (
        "Hypothèse A1 INVALIDE : ReadableSpan._attributes n'est pas mutable dans on_end(). "
        "Solution de repli : implémenter le scrub au niveau SpanExporter.export() "
        "(intercepter la liste SpanData avant l'appel HTTP)."
    )
