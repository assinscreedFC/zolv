"""Tests unitaires pour src.eval.dataset.load_golden.

Aucune DB, aucun LLM — tests purement unitaires avec tmp_path.
"""
import json
from pathlib import Path

import pytest

from src.eval.dataset import load_golden


def _write_jsonl(path: Path, lines: list) -> None:
    """Helper : écrit une liste de dicts/strings dans un fichier .jsonl."""
    with path.open("w", encoding="utf-8") as f:
        for line in lines:
            if isinstance(line, dict):
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
            else:
                f.write(line + "\n")


class TestLoadGoldenValid:
    def test_load_golden_valid(self, tmp_path: Path) -> None:
        """load_golden() retourne une liste de dicts pour un fichier valide."""
        golden = tmp_path / "golden.jsonl"
        _write_jsonl(golden, [
            {"question": "Quel est le délai de retour ?", "ground_truth": "30 jours."},
            {"question": "Comment créer un compte ?", "ground_truth": "Via le formulaire."},
        ])
        rows = load_golden(golden)
        assert len(rows) == 2
        assert rows[0]["question"] == "Quel est le délai de retour ?"
        assert rows[0]["ground_truth"] == "30 jours."
        assert rows[1]["question"] == "Comment créer un compte ?"

    def test_load_golden_missing_fields(self, tmp_path: Path) -> None:
        """load_golden() lève ValueError si ground_truth est absent (mentionne la ligne)."""
        golden = tmp_path / "golden.jsonl"
        _write_jsonl(golden, [
            {"question": "Question valide ?", "ground_truth": "Réponse."},
            {"question": "Question sans ground_truth ?"},
        ])
        with pytest.raises(ValueError, match="2"):
            load_golden(golden)

    def test_load_golden_missing_question(self, tmp_path: Path) -> None:
        """load_golden() lève ValueError si question est absente (mentionne la ligne)."""
        golden = tmp_path / "golden.jsonl"
        _write_jsonl(golden, [
            {"ground_truth": "Réponse sans question."},
        ])
        with pytest.raises(ValueError, match="1"):
            load_golden(golden)

    def test_load_golden_blank_lines_skipped(self, tmp_path: Path) -> None:
        """Les lignes vides sont ignorées silencieusement."""
        golden = tmp_path / "golden.jsonl"
        lines = [
            "",
            '{"question": "Q1 ?", "ground_truth": "R1."}',
            "   ",
            '{"question": "Q2 ?", "ground_truth": "R2."}',
            "",
        ]
        with golden.open("w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        rows = load_golden(golden)
        assert len(rows) == 2

    def test_load_golden_empty_file(self, tmp_path: Path) -> None:
        """load_golden() lève ValueError pour un fichier vide."""
        golden = tmp_path / "golden.jsonl"
        golden.write_text("", encoding="utf-8")
        with pytest.raises(ValueError):
            load_golden(golden)

    def test_load_golden_invalid_json(self, tmp_path: Path) -> None:
        """load_golden() lève ValueError avec le numéro de ligne si JSON cassé."""
        golden = tmp_path / "golden.jsonl"
        lines = [
            '{"question": "Q1 ?", "ground_truth": "R1."}',
            "{invalid json line",
        ]
        with golden.open("w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        with pytest.raises(ValueError, match="2"):
            load_golden(golden)


class TestLoadGoldenRealFile:
    def test_golden_file_loads(self) -> None:
        """eval/golden.jsonl (fichier committé) retourne >= 10 lignes valides."""
        golden_path = Path("eval/golden.jsonl")
        rows = load_golden(golden_path)
        assert len(rows) >= 10
        for row in rows:
            assert row.get("question"), f"question vide dans {row}"
            assert row.get("ground_truth"), f"ground_truth vide dans {row}"
