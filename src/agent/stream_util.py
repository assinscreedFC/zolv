"""Helper de streaming sûr pour les nœuds de l'agent.

`langgraph.config.get_stream_writer()` lève `RuntimeError: Called get_config
outside of a runnable context` quand un nœud est invoqué hors d'un run de graphe
(typiquement les tests unitaires qui appellent `classify_node(...)` directement,
ou tout appel synchrone hors `graph.astream(...)`).

`safe_stream_writer()` dégrade proprement en writer no-op dans ce cas : les events
de statut/token SSE sont émis quand le nœud tourne dans `graph.astream`, et
silencieusement ignorés sinon. Module leaf (aucune dépendance sur graph/nodes)
pour éviter les imports circulaires.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langgraph.config import get_stream_writer


def _noop(*_args: Any, **_kwargs: Any) -> None:
    return None


def safe_stream_writer() -> Callable[..., None]:
    """Retourne le stream writer LangGraph courant, ou un no-op hors contexte run.

    Returns:
        Le callable writer (`writer({...})`) si on est dans un run de graphe,
        sinon une fonction no-op — l'appelant n'a pas à gérer le contexte.
    """
    try:
        return get_stream_writer()
    except RuntimeError:
        return _noop
