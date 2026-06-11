"""Fonctions pures GUARD-01/02/03 — garde-fous anti-hallucination (Phase 4).

sigmoid : normalise les logits bruts bge-reranker-v2-m3 vers [0, 1].
compute_confidence : confiance hybride = mean(sigmoid(score)) sur passages cités.

Ces fonctions sont sans effet de bord et testables en isolation.
"""
from __future__ import annotations

import math

from src.config import settings

# Alias exposé pour faciliter l'import dans les tests et les nœuds
RELEVANCE_FLOOR: float = settings.RELEVANCE_FLOOR


def sigmoid(x: float) -> float:
    """Normalise un logit brut vers [0, 1] via la fonction sigmoïde.

    Les scores bruts du cross-encoder bge-reranker-v2-m3 sont des logits non
    bornés (intervalle observé : ~-8 à +5). sigmoid ramène ces valeurs dans
    [0, 1] de façon monotone et stable (Pitfall 4 RESEARCH).
    """
    return 1.0 / (1.0 + math.exp(-x))


def compute_confidence(passages: list[dict], citations: list[str]) -> float:
    """Calcule la confiance hybride GUARD-03.

    - Trouve les passages cités par leur id composé {document_id}:{chunk_index}.
    - Applique sigmoid sur leur score brut rerank.
    - Retourne la moyenne, ou 0.0 si aucune citation valide.

    Args:
        passages: List de passages dict avec champ 'id' et 'score'.
        citations: List d'ids de passages cités par le draft.

    Returns:
        float dans [0.0, 1.0] — confiance hybride sur les passages cités.
    """
    if not citations or not passages:
        return 0.0

    id_to_score = {p["id"]: p.get("score", 0.0) for p in passages}
    cited_scores = [sigmoid(id_to_score[cid]) for cid in citations if cid in id_to_score]

    if not cited_scores:
        return 0.0

    return sum(cited_scores) / len(cited_scores)
