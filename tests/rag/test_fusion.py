"""Tests unitaires pour la fusion RRF (Reciprocal Rank Fusion) — RAG-01.

Ces tests sont purement unitaires (pas de DB) — ils vérifient la logique
de fusion sur des listes de UUID simulées.

RED Wave 0 : src/rag/fusion.py n'existe pas encore → ces tests échouent à l'import.
"""
from __future__ import annotations

import uuid

import pytest

from src.rag.fusion import reciprocal_rank_fusion


def _ids(n: int) -> list[uuid.UUID]:
    """Génère n UUIDs déterministes pour les tests."""
    return [uuid.UUID(int=i) for i in range(n)]


def test_rrf_dedup_and_sort() -> None:
    """Un chunk présent dans les deux listes accumule un score supérieur aux autres.

    Scénario :
    - vector_ids = [A, B, C] (rangs 1, 2, 3)
    - lexical_ids = [C, A, D] (rangs 1, 2, 3)

    Attendu :
    - A : 1/(60+1) + 1/(60+2) ≈ 0.01639 + 0.01613 = 0.03252
    - C : 1/(60+3) + 1/(60+1) ≈ 0.01587 + 0.01639 = 0.03226
    - B : 1/(60+2) ≈ 0.01613 (uniquement dans vector)
    - D : 1/(60+3) ≈ 0.01587 (uniquement dans lexical)

    Tri décroissant attendu : A > C > B > D
    """
    ids = _ids(4)
    a, b, c, d = ids

    vector_ids = [a, b, c]
    lexical_ids = [c, a, d]

    result = reciprocal_rank_fusion(vector_ids, lexical_ids, k=60)

    # A est dans les deux listes en bonne position → score le plus élevé
    assert result[0] == a, f"A doit être premier (présent dans les 2 listes), got {result[0]}"

    # C est aussi dans les deux listes → deuxième
    assert result[1] == c, f"C doit être second (présent dans les 2 listes), got {result[1]}"

    # B et D ne sont que dans une liste
    assert b in result[2:], "B doit être en fin de liste (1 seule liste)"
    assert d in result[2:], "D doit être en fin de liste (1 seule liste)"

    # Tri décroissant — vérification globale
    assert len(result) == 4, f"Doit retourner 4 éléments distincts, got {len(result)}"

    # Vérification que les scores sont bien décroissants
    # (propriété fondamentale du RRF)
    k = 60
    scores: dict[uuid.UUID, float] = {}
    for rank, cid in enumerate([a, b, c], start=1):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    for rank, cid in enumerate([c, a, d], start=1):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)

    for i in range(len(result) - 1):
        assert scores[result[i]] >= scores[result[i + 1]], (
            f"Tri décroissant violé : scores[{result[i]}]={scores[result[i]]:.6f} "
            f"< scores[{result[i+1]}]={scores[result[i+1]]:.6f}"
        )


def test_rrf_single_list() -> None:
    """RRF sur une seule liste (lexical vide) préserve l'ordre original."""
    ids = _ids(3)
    result = reciprocal_rank_fusion(ids, [], k=60)
    assert result == ids, "Avec une liste vide, l'ordre de la liste non-vide doit être préservé"


def test_rrf_empty_lists() -> None:
    """RRF sur deux listes vides retourne une liste vide."""
    result = reciprocal_rank_fusion([], [], k=60)
    assert result == [], "RRF sur deux listes vides doit retourner []"


def test_rrf_deduplication() -> None:
    """RRF ne retourne pas de doublons même si un ID est dans les deux listes."""
    ids = _ids(3)
    result = reciprocal_rank_fusion(ids, ids, k=60)
    assert len(result) == len(set(result)), "RRF ne doit pas retourner de doublons"
    assert len(result) == 3, "RRF doit dédupliquer les IDs communs"
