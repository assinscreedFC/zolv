"""Tests OBS-01 — garantie zéro egress : aucun OTLPSpanExporter sans endpoint configuré.

Vérifie que :
- Sans OTEL_EXPORTER_OTLP_ENDPOINT, setup_tracing() n'enregistre aucun OTLPSpanExporter
  vers un host non-local (garantie zéro egress souveraineté RGPD).
- Avec OTEL_EXPORTER_OTLP_ENDPOINT configuré, un OTLPSpanExporter est bien attaché.
"""
from __future__ import annotations

import pytest

opentelemetry = pytest.importorskip(
    "opentelemetry",
    reason="opentelemetry-sdk non installé — installer le groupe [obs]",
)

from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

from src.observability import PIIScrubSpanProcessor, setup_tracing


def _collect_processors(provider: object) -> list:
    """Extrait récursivement tous les SpanProcessors du SynchronousMultiSpanProcessor."""
    # Le TracerProvider interne OTel stocke les processors dans
    # ._active_span_processor._span_processors (SynchronousMultiSpanProcessor)
    active = getattr(provider, "_active_span_processor", None)
    if active is None:
        return []
    # SynchronousMultiSpanProcessor expose _span_processors
    processors = getattr(active, "_span_processors", None)
    if processors is None:
        # Fallback : peut-être un seul processor direct
        return [active]
    return list(processors)


def _has_otlp_exporter(processors: list) -> bool:
    """Retourne True si l'un des processors enveloppe un OTLPSpanExporter."""
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    except ImportError:
        return False  # Paquet non installé — impossible d'avoir un OTLP exporter

    for proc in processors:
        # BatchSpanProcessor et SimpleSpanProcessor stockent l'exporter dans .span_exporter
        exporter = getattr(proc, "span_exporter", None)
        if isinstance(exporter, OTLPSpanExporter):
            return True
    return False


def test_no_otlp_exporter_without_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sans OTEL_EXPORTER_OTLP_ENDPOINT, aucun OTLPSpanExporter attaché (zéro egress).

    Le PIIScrubSpanProcessor doit rester présent même sans export réseau.
    """
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.setenv("OTEL_CONSOLE_EXPORT", "false")

    provider = setup_tracing()

    # Si [obs] non installé, setup_tracing() retourne None — le test n'a pas de sens
    if provider is None:
        pytest.skip("groupe [obs] non installé — setup_tracing() retourne None")

    processors = _collect_processors(provider)

    # Garantie zéro egress : aucun OTLPSpanExporter attaché par défaut
    assert not _has_otlp_exporter(processors), (
        "VIOLATION zéro egress : un OTLPSpanExporter est attaché alors qu'OTEL_EXPORTER_OTLP_ENDPOINT "
        "est vide. Vérifier setup_tracing() — l'OTLP ne doit être attaché que si l'endpoint est configuré."
    )

    # Le scrubber PII doit toujours être présent pour protéger les spans locaux
    scrubber_present = any(isinstance(p, PIIScrubSpanProcessor) for p in processors)
    assert scrubber_present, (
        "PIIScrubSpanProcessor absent des processors — le scrubber PII doit toujours être présent."
    )

    # Cleanup pour ne pas polluer les autres tests
    try:
        provider.shutdown()
    except Exception:
        pass


def test_otlp_exporter_present_when_endpoint_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avec OTEL_EXPORTER_OTLP_ENDPOINT configuré, un OTLPSpanExporter est bien attaché.

    Skip si le paquet opentelemetry-exporter-otlp-proto-http n'est pas installé.
    """
    pytest.importorskip(
        "opentelemetry.exporter.otlp.proto.http.trace_exporter",
        reason="opentelemetry-exporter-otlp-proto-http non installé — groupe [obs] requis",
    )

    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
    monkeypatch.setenv("OTEL_CONSOLE_EXPORT", "false")

    provider = setup_tracing()

    if provider is None:
        pytest.skip("groupe [obs] non installé — setup_tracing() retourne None")

    processors = _collect_processors(provider)

    assert _has_otlp_exporter(processors), (
        "OTLPSpanExporter absent alors que OTEL_EXPORTER_OTLP_ENDPOINT est configuré. "
        "Vérifier la logique conditionnelle dans setup_tracing()."
    )

    try:
        provider.shutdown()
    except Exception:
        pass
