"""Recalibration EWMA — seuil auto-send auto-calibré (LEARN-03).

Fonctions pures (facilement testables) :
- compute_ewma : EWMA récursive chronologique (du plus ancien au plus récent).
- ewma_to_threshold : clamp dur [LEARN_THRESHOLD_MIN, LEARN_THRESHOLD_MAX] + offset.

Le caller (recalibrate_threshold_job dans worker.py) garantit que la liste
passée à compute_ewma est non-vide — ValueError levée sinon (défense en profondeur).

Sécurité (T-12-10) : ewma_to_threshold clamp [0.70, 0.95] rend impossible
un seuil qui désactiverait l'escalade (0) ou bloquerait tout envoi auto (1).
"""
from __future__ import annotations


def compute_ewma(values: list[float], alpha: float) -> float:
    """Calcule une EWMA récursive sur une liste de valeurs ordonnées chronologiquement.

    Les valeurs les plus récentes (en fin de liste) ont davantage de poids qu'en
    moyenne simple — propriété fondamentale de l'EWMA.

    Args:
        values: Liste de floats ordonnée du plus ancien (index 0) au plus récent.
                Doit être non-vide — ValueError sinon.
        alpha: Facteur de lissage ∈ (0, 1). 0.1 verrouillé par ROADMAP (LEARN_EWMA_ALPHA).

    Returns:
        Valeur EWMA finale (float).

    Raises:
        ValueError: Si values est vide (le caller doit vérifier la liste avant d'appeler).
    """
    if not values:
        raise ValueError("compute_ewma reçoit une liste vide — le caller doit vérifier avant d'appeler")

    ewma = values[0]
    for v in values[1:]:
        ewma = alpha * v + (1.0 - alpha) * ewma
    return ewma


def ewma_to_threshold(ewma: float) -> float:
    """Convertit une valeur EWMA en seuil auto-send clamped [LEARN_THRESHOLD_MIN, LEARN_THRESHOLD_MAX].

    Applique un offset (+LEARN_THRESHOLD_OFFSET) pour que les cas similaires aux
    réponses corrigées soient désormais escaladés. Le clamp est le contrôle de
    sécurité principal (T-12-10) — un EWMA non-clampé à 0 auto-enverrait tout.

    Args:
        ewma: Valeur EWMA brute issue de compute_ewma.

    Returns:
        Nouveau seuil auto-send, toujours dans [LEARN_THRESHOLD_MIN, LEARN_THRESHOLD_MAX].
    """
    from src.config import settings

    raw = ewma + settings.LEARN_THRESHOLD_OFFSET
    return min(settings.LEARN_THRESHOLD_MAX, max(settings.LEARN_THRESHOLD_MIN, raw))
