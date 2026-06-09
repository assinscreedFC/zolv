"""Tests pour la migration baseline Alembic (plan 01-02).

Ces tests valident la structure de la migration sans nécessiter une vraie connexion Postgres.
Le vrai `alembic upgrade head` est vérifié en smoke au plan 03 (docker compose run --rm migrate).
"""


def test_baseline_revision_metadata() -> None:
    """Vérifie que la révision 0001 est bien une baseline (down_revision=None)."""
    import importlib.util
    import pathlib

    migration_path = (
        pathlib.Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0001_init.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0001", migration_path)
    assert spec is not None and spec.loader is not None, "Impossible de charger le module 0001_init.py"

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[attr-defined]

    assert module.revision == "0001", f"revision attendue '0001', obtenue '{module.revision}'"
    assert module.down_revision is None, (
        f"down_revision doit être None (baseline), obtenu '{module.down_revision}'"
    )


def test_baseline_is_idempotent() -> None:
    """Vérifie que la migration utilise CREATE EXTENSION IF NOT EXISTS (idempotence — T-02-02).

    Le `IF NOT EXISTS` garantit que `alembic upgrade head` peut être relancé
    par Compose sans erreur même si l'extension est déjà installée (Pitfall 2).
    """
    import pathlib

    migration_path = (
        pathlib.Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0001_init.py"
    )
    source = migration_path.read_text(encoding="utf-8")

    assert "CREATE EXTENSION IF NOT EXISTS vector" in source, (
        "La migration doit utiliser 'CREATE EXTENSION IF NOT EXISTS vector' pour l'idempotence"
    )
    assert "DROP EXTENSION IF EXISTS vector" in source, (
        "Le downgrade doit utiliser 'DROP EXTENSION IF EXISTS vector' pour l'idempotence"
    )
