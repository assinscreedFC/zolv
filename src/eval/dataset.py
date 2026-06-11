"""Chargement du golden dataset JSONL pour l'éval RAGAS (EVAL-01).

Format attendu : une ligne JSON par question, chacune avec les champs
'question' et 'ground_truth'. Les lignes vides sont ignorées.
"""
from __future__ import annotations

import json
from pathlib import Path


def load_golden(path: Path) -> list[dict]:
    """Charge un fichier .jsonl golden dataset.

    Args:
        path: Chemin vers le fichier .jsonl.

    Returns:
        list[dict] — chaque dict contient au minimum 'question' et 'ground_truth'.

    Raises:
        ValueError: Si le fichier est vide, si une ligne est du JSON invalide,
                    ou si 'question' ou 'ground_truth' est absent/vide.
    """
    rows: list[dict] = []
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"golden.jsonl line {lineno}: {e}") from e
            if not row.get("question") or not row.get("ground_truth"):
                raise ValueError(
                    f"golden.jsonl line {lineno}: 'question' et 'ground_truth' requis"
                )
            rows.append(row)

    if not rows:
        raise ValueError(f"golden.jsonl est vide ou introuvable : {path}")

    return rows
