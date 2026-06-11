"""Sérialisation et affichage des résultats d'éval RAGAS (EVAL-01).

Duck-typing : ce module ne dépend PAS de ragas — il opère sur le résultat
via les méthodes to_pandas() et items() (protocole EvaluationResult RAGAS).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_report(result: Any, path: Path) -> None:
    """Sérialise un EvaluationResult RAGAS en JSON.

    Args:
        result: Objet exposant .to_pandas() (→ DataFrame avec .to_dict())
                et .items() (→ itérable (metric_name, score)).
        path: Chemin de sortie (les répertoires parents sont créés si nécessaire).
    """
    scores: list[dict] = []
    if hasattr(result, "to_pandas"):
        df = result.to_pandas()
        if hasattr(df, "to_dict"):
            scores = df.to_dict(orient="records")

    mean_scores: dict[str, float] = {}
    if hasattr(result, "items"):
        for metric_name, score in result.items():
            if isinstance(score, (int, float)):
                mean_scores[metric_name] = float(score)

    data = {
        "scores": scores,
        "mean_scores": mean_scores,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def print_table(result: Any) -> None:
    """Imprime les scores moyens sous forme de table ASCII avec barres de progression.

    Args:
        result: Objet exposant .items() → itérable (metric_name, score).
    """
    print("\n=== RAGAS Evaluation Report ===")
    if hasattr(result, "items"):
        for metric_name, score in result.items():
            if isinstance(score, (int, float)):
                score_f = float(score)
                bar_len = int(score_f * 20)
                bar = "█" * bar_len + "░" * (20 - bar_len)
                print(f"  {metric_name:<30} {score_f:.3f}  [{bar}]")
    print()
