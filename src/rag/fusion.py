"""Fusion par Reciprocal Rank Fusion (RRF) — RAG-01, D-01.

Algorithme purement Python, sans dépendance externe. Combine deux listes
de rangs (vecteur + lexical) en dédupliquant et triant par score décroissant.

Formule RRF : score(id) = sum(1 / (k + rank)) pour chaque liste où l'id apparaît.
Les rangs commencent à 1. Pas de normalisation min/max (opère sur les rangs bruts).
"""
from __future__ import annotations

from uuid import UUID


def reciprocal_rank_fusion(
    vector_ids: list[UUID],
    lexical_ids: list[UUID],
    k: int = 60,
) -> list[UUID]:
    """Combine deux listes de rangs en un seul classement RRF.

    Les IDs présents dans les deux listes accumulent des scores plus élevés
    (déduplication naturelle). L'ordre retourné est décroissant par score.

    Args:
        vector_ids: IDs ordonnés par distance cosine (meilleur en premier).
        lexical_ids: IDs ordonnés par ts_rank_cd FTS (meilleur en premier).
        k: Constante RRF (défaut 60, valeur canonique Robertson 2009).

    Returns:
        list[UUID] — IDs dédupliqués, triés par score RRF décroissant.
    """
    scores: dict[UUID, float] = {}

    for rank, uid in enumerate(vector_ids, start=1):
        scores[uid] = scores.get(uid, 0.0) + 1.0 / (k + rank)

    for rank, uid in enumerate(lexical_ids, start=1):
        scores[uid] = scores.get(uid, 0.0) + 1.0 / (k + rank)

    return sorted(scores, key=lambda uid: scores[uid], reverse=True)
