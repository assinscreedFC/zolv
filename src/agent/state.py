"""AgentState TypedDict — schéma d'état du graphe LangGraph (Phase 4, GA1).

Le state est JSON-sérialisable (checkpointer Postgres) — les passages sont
stockés en list[dict] (pas list[RankedPassage]) et UUID en str.
"""
from __future__ import annotations

from typing import TypedDict
from uuid import UUID

# Taxonomie d'intentions reconnues par le nœud classify (AGENT-01, GA2)
INTENTS = ("kb_question", "order_status", "return", "smalltalk", "other")


class AgentState(TypedDict):
    message: str                   # message client entrant (non loggé — Pitfall 6 PII)
    conversation_id: UUID          # = thread_id LangGraph (AGENT-04)
    intent: str | None             # sortie classify_node (AGENT-01)
    passages: list[dict] | None    # sortie retrieve_node — list[dict] JSON-safe (Pitfall 2)
    draft: str | None              # sortie draft_node (GUARD-01)
    citations: list[str] | None    # IDs passages cités, validés par guardrail (GUARD-02)
    confidence: float | None       # score hybride sigmoid — sortie guardrail_node (GUARD-03)
    decision: str | None           # "auto_sent" | "escalated" — sortie decide_node (AGENT-03)
    escalation_reason: str | None  # code raison escalade pour log structuré (GA4)
