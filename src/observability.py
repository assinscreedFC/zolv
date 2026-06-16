"""Module d'observabilité Zolv — TracerProvider local, PIIScrubSpanProcessor, callback LiteLLM.

Design :
- Importable sans le groupe optionnel [obs] (imports lazy via slots patchables).
- setup_tracing() retourne None gracieusement si opentelemetry-sdk n'est pas installé.
- LOCAL-ONLY par défaut (zéro egress) — OTLPSpanExporter uniquement si
  OTEL_EXPORTER_OTLP_ENDPOINT est explicitement configuré (OBS-01).
- PIIScrubSpanProcessor placé EN PREMIER dans la chaîne — aucun exporteur en aval
  ne voit de PII brute (OBS-02, T-08-09).
- Callback LiteLLM appende (jamais n'assigne) litellm.success_callback (Pitfall 4).

NE PAS importer langfuse ici — différé v2.1 (OBS-05).
"""
from __future__ import annotations

import os
import re
from typing import Any

# ---------------------------------------------------------------------------
# Slots lazy patchables — pattern src/eval/runner.py
# ---------------------------------------------------------------------------

_TracerProvider_cls: Any = None
_BatchSpanProcessor_cls: Any = None
_SimpleSpanProcessor_cls: Any = None
_ConsoleSpanExporter_cls: Any = None
_OTLPSpanExporter_cls: Any = None


def _get_tracer_provider_cls() -> Any:
    global _TracerProvider_cls
    if _TracerProvider_cls is None:
        from opentelemetry.sdk.trace import TracerProvider
        _TracerProvider_cls = TracerProvider
    return _TracerProvider_cls


def _get_batch_processor_cls() -> Any:
    global _BatchSpanProcessor_cls
    if _BatchSpanProcessor_cls is None:
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        _BatchSpanProcessor_cls = BatchSpanProcessor
    return _BatchSpanProcessor_cls


def _get_simple_processor_cls() -> Any:
    global _SimpleSpanProcessor_cls
    if _SimpleSpanProcessor_cls is None:
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        _SimpleSpanProcessor_cls = SimpleSpanProcessor
    return _SimpleSpanProcessor_cls


def _get_console_exporter_cls() -> Any:
    global _ConsoleSpanExporter_cls
    if _ConsoleSpanExporter_cls is None:
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter
        _ConsoleSpanExporter_cls = ConsoleSpanExporter
    return _ConsoleSpanExporter_cls


def _get_otlp_exporter_cls() -> Any:
    global _OTLPSpanExporter_cls
    if _OTLPSpanExporter_cls is None:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        _OTLPSpanExporter_cls = OTLPSpanExporter
    return _OTLPSpanExporter_cls


# ---------------------------------------------------------------------------
# Constantes PII
# ---------------------------------------------------------------------------

_PII_PATTERNS = [
    (re.compile(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}'), '[EMAIL]'),
    (re.compile(r'\b(?:CMD|ORD|REF|#)\d{4,12}\b', re.IGNORECASE), '[ORDER_ID]'),
    (re.compile(r'\b0[1-9](?:[\s.\-]?\d{2}){4}\b'), '[PHONE]'),
]

_PII_ATTRIBUTE_KEYS = frozenset({
    "input.value", "output.value", "gen_ai.prompt", "gen_ai.completion",
    "llm.input_messages", "llm.output_messages",
})


def _scrub_value(value: str) -> str:
    """Applique chaque pattern PII et retourne la valeur redactée."""
    for pattern, placeholder in _PII_PATTERNS:
        value = pattern.sub(placeholder, value)
    return value


# ---------------------------------------------------------------------------
# PIIScrubSpanProcessor
# ---------------------------------------------------------------------------

class PIIScrubSpanProcessor:
    """SpanProcessor qui redacte la PII des attributs de span avant export.

    Duck-typing intentionnel — n'hérite pas de SpanProcessor au module-level
    pour rester importable sans le groupe [obs] installé.

    Placé EN PREMIER dans la chaîne add_span_processor() — aucun exporteur
    en aval ne reçoit de données brutes (T-08-09, OBS-02).

    Note OTel SDK 1.40+ : le SDK appelle _on_ending() (span encore mutable)
    avant on_end() (ReadableSpan). On implémente les deux pour compatibilité.
    """

    def _scrub_span_attributes(self, span: Any) -> None:
        """Redacte les attributs PII — utilisé dans _on_ending et on_end."""
        attrs = getattr(span, "_attributes", None)
        if attrs is None:
            return
        for key in list(attrs.keys()):
            if key in _PII_ATTRIBUTE_KEYS and isinstance(attrs[key], str):
                attrs[key] = _scrub_value(attrs[key])

    def on_start(self, span: Any, parent_context: Any = None) -> None:
        pass

    def _on_ending(self, span: Any) -> None:
        """Appelé par OTel SDK 1.40+ avant finalisation du span (span encore mutable)."""
        self._scrub_span_attributes(span)

    def on_end(self, span: Any) -> None:
        """Appelé après finalisation — fallback pour les versions SDK antérieures à 1.40."""
        self._scrub_span_attributes(span)

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


# ---------------------------------------------------------------------------
# Callback LiteLLM — injection coût/tokens dans le span courant
# ---------------------------------------------------------------------------

def _litellm_success_callback(
    kwargs: Any,
    completion_response: Any,
    start_time: Any,
    end_time: Any,
) -> None:
    """LiteLLM success callback — injecte coût/tokens dans le span OTel courant.

    Tout le corps dans un try/except — jamais bloquer le hot-path (T-08-11).
    """
    try:
        from opentelemetry import trace
        span = trace.get_current_span()
        if span.is_recording():
            usage = getattr(completion_response, "usage", None)
            if usage:
                span.set_attribute(
                    "gen_ai.usage.input_tokens",
                    getattr(usage, "prompt_tokens", None) or 0,
                )
                span.set_attribute(
                    "gen_ai.usage.output_tokens",
                    getattr(usage, "completion_tokens", None) or 0,
                )
                cost = getattr(completion_response, "_hidden_params", {}).get("response_cost")
                if cost is not None:
                    span.set_attribute("gen_ai.usage.cost_usd", cost)
    except Exception:
        pass  # Jamais bloquer le hot-path


def register_litellm_callbacks() -> None:
    """Enregistre le callback LiteLLM pour injection OTel — APPEND, jamais assign (Pitfall 4)."""
    import litellm
    if _litellm_success_callback not in litellm.success_callback:
        litellm.success_callback.append(_litellm_success_callback)


# ---------------------------------------------------------------------------
# setup_tracing / shutdown_tracing
# ---------------------------------------------------------------------------

def setup_tracing() -> Any:
    """Initialise le TracerProvider global. Appeler depuis lifespan().

    Retourne le provider pour shutdown() au lifespan exit.
    Si le groupe [obs] n'est pas installé, retourne None sans lever (prod sans tracing).

    Garantie zéro egress (OBS-01, T-08-10) :
    - Sans OTEL_EXPORTER_OTLP_ENDPOINT : aucun OTLPSpanExporter attaché.
    - Avec endpoint configuré : BatchSpanProcessor(OTLPSpanExporter) attaché.
    - OTEL_CONSOLE_EXPORT=true : ConsoleSpanExporter local uniquement.
    """
    try:
        from opentelemetry import trace

        TracerProvider = _get_tracer_provider_cls()
        provider = TracerProvider()

        # 1. PIIScrubSpanProcessor EN PREMIER — aucun exporteur en aval ne voit de PII brute
        provider.add_span_processor(PIIScrubSpanProcessor())

        # 2. Export conditionnel — zéro egress par défaut
        otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
        if otlp_endpoint:
            # Export réseau uniquement si endpoint explicitement configuré
            OTLPSpanExporter = _get_otlp_exporter_cls()
            BatchSpanProcessor = _get_batch_processor_cls()
            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint))
            )
        elif os.getenv("OTEL_CONSOLE_EXPORT", "false").lower() == "true":
            # Export console local (debug uniquement)
            ConsoleSpanExporter = _get_console_exporter_cls()
            SimpleSpanProcessor = _get_simple_processor_cls()
            provider.add_span_processor(
                SimpleSpanProcessor(ConsoleSpanExporter())
            )
        # Sinon : aucun exporteur réseau attaché (garantie zéro egress prouvée par test_local_export.py)

        trace.set_tracer_provider(provider)
        register_litellm_callbacks()
        return provider

    except ImportError:
        return None  # [obs] non installé — prod sans tracing


def shutdown_tracing(provider: Any) -> None:
    """Arrête proprement le TracerProvider. Appeler au lifespan exit."""
    if provider is not None:
        provider.shutdown()
