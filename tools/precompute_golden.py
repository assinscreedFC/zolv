"""Pré-calcul Option A du golden set (OBS-03).

Enrichit eval/golden.jsonl avec actual_output (réponse de l'agent) et contexts
(passages récupérés) pour chaque ligne. Le golden enrichi est gate-ready (judge-only,
sans appel agent live en CI).

Prérequis :
  - Proxy LiteLLM local disponible (LITELLM_BASE_URL dans .env)
  - Base de données Postgres accessible (DATABASE_URL dans .env)
  - Stack docker compose up (ou services démarrés manuellement)

Usage :
  uv run python tools/precompute_golden.py [--golden eval/golden.jsonl] [--dry-run]

Après exécution, committer eval/golden.jsonl enrichi :
  git add eval/golden.jsonl && git commit -m "chore: pré-calculer golden (Option A)"

Puis vérifier que test_golden_is_precomputed passe :
  uv run python -m pytest tests/test_eval/test_ci_gate.py::test_golden_is_precomputed -q
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path


async def _precompute(golden_path: Path, dry_run: bool = False) -> None:
    """Enrichit chaque ligne du golden avec actual_output et contexts."""
    # Imports lazy — nécessite [eval] installé
    from src.config import settings
    from src.db import async_session_factory
    from src.eval.dataset import load_golden
    from src.models.conversation import Conversation

    # Imports patchables (align avec runner.py)
    from src.eval.runner import _get_retrieve, _get_run_agent

    retrieve = _get_retrieve()
    run_agent = _get_run_agent()

    rows = load_golden(golden_path)
    enriched: list[dict] = []

    print(f"Pré-calcul de {len(rows)} lignes depuis {golden_path} ...")

    for i, row in enumerate(rows):
        print(f"  [{i + 1}/{len(rows)}] {row['question'][:60]}...")

        async with async_session_factory() as session:
            conv = Conversation(
                id=uuid.uuid4(),
                status="open",
                channel="eval",  # T-06-08 — filtré du dashboard
            )
            session.add(conv)
            await session.flush()

            passages = await retrieve(session, row["question"])
            contexts = [p.text for p in passages]

            result = await run_agent(row["question"], conv.id, session)
            await session.commit()

        actual_output: str = result.get("draft") or ""

        enriched.append(
            {
                "question": row["question"],
                "ground_truth": row["ground_truth"],
                "actual_output": actual_output,
                "contexts": contexts,
            }
        )

        print(f"    actual_output: {actual_output[:80]!r}")
        print(f"    contexts: {len(contexts)} passages")

    if dry_run:
        print(f"\n[DRY-RUN] {len(enriched)} lignes prêtes — fichier NON modifié.")
        return

    # Réécrire le golden avec les données enrichies
    output = "\n".join(json.dumps(r, ensure_ascii=False) for r in enriched) + "\n"
    golden_path.write_text(output, encoding="utf-8")

    print(f"\nGolden enrichi ({len(enriched)} lignes) écrit dans {golden_path}.")
    print("Prochaine étape :")
    print("  git add eval/golden.jsonl && git commit -m 'chore: pré-calculer golden (Option A)'")
    print("  uv run python -m pytest tests/test_eval/test_ci_gate.py::test_golden_is_precomputed -q")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pré-calculer eval/golden.jsonl (Option A)")
    parser.add_argument(
        "--golden",
        type=Path,
        default=Path("eval/golden.jsonl"),
        help="Chemin vers le golden set JSONL (défaut : eval/golden.jsonl)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simuler sans écrire le fichier",
    )
    args = parser.parse_args()

    if not args.golden.exists():
        print(f"Erreur : {args.golden} introuvable.", file=sys.stderr)
        sys.exit(1)

    asyncio.run(_precompute(args.golden, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
