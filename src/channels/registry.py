"""ChannelRegistry — dispatch module-level par nom de canal (CHAN-04).

Singleton de module (dict) cohérent avec la convention codebase v1.0
(settings, limiter, async_session_factory sont aussi des attributs module-level).
register_defaults() est appelé depuis main.py lifespan au démarrage de l'app.
"""
from __future__ import annotations

from src.channels.base import ChannelAdapter

# Registry module-level : pas de classe, cohérent avec les singletons v1.0
_registry: dict[str, ChannelAdapter] = {}


def register(name: str, adapter: ChannelAdapter) -> None:
    """Enregistrer un adaptateur sous un nom de canal.

    Args:
        name: Nom du canal (ex: 'widget', 'email', 'telegram').
        adapter: Instance satisfaisant le Protocol ChannelAdapter.
    """
    _registry[name] = adapter


def get(name: str) -> ChannelAdapter | None:
    """Récupérer l'adaptateur pour un nom de canal.

    Args:
        name: Nom du canal.

    Returns:
        L'adaptateur enregistré, ou None si le canal est inconnu.
    """
    return _registry.get(name)


def register_defaults() -> None:
    """Enregistrer les adaptateurs intégrés (appelé depuis main.py lifespan).

    Import local de WidgetAdapter pour éviter l'import circulaire au chargement du module.
    Les Phases 9-11 ajouteront ici email/telegram/slack/whatsapp.
    """
    from src.channels.widget import WidgetAdapter

    register("widget", WidgetAdapter())
