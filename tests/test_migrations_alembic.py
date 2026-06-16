"""Tests pour les migrations Alembic (plans 01-02 et 02-02).

Ces tests valident la structure des migrations sans nécessiter une vraie connexion Postgres.
Le vrai `alembic upgrade head` est vérifié en smoke au plan 03 (docker compose run --rm migrate).
"""
import importlib.util
import pathlib
import pytest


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


# ---------------------------------------------------------------------------
# Tests migration 0002 — documents + chunks + HNSW (plan 02-02)
# ---------------------------------------------------------------------------

def _load_migration_0002() -> object:
    migration_path = (
        pathlib.Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0002_documents_chunks.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0002", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def test_0002_revision_metadata() -> None:
    """0002 enchaîne correctement sur 0001."""
    module = _load_migration_0002()
    assert module.revision == "0002", f"revision attendue '0002', obtenue '{module.revision}'"  # type: ignore[attr-defined]
    assert module.down_revision == "0001", (  # type: ignore[attr-defined]
        f"down_revision doit être '0001', obtenu '{module.down_revision}'"  # type: ignore[attr-defined]
    )


def test_0002_contains_hnsw_index() -> None:
    """La migration utilise op.create_index avec postgresql_using='hnsw' (D-03)."""
    source = (
        pathlib.Path(__file__).parent.parent
        / "alembic" / "versions" / "0002_documents_chunks.py"
    ).read_text(encoding="utf-8")

    assert 'postgresql_using="hnsw"' in source, "Index HNSW manquant (D-03)"
    assert "vector_cosine_ops" in source, "postgresql_ops vector_cosine_ops manquant"
    assert "Vector(1024)" in source, "Type Vector(1024) manquant (D-03)"


def test_0002_contains_cascade() -> None:
    """La FK document_id a ondelete='CASCADE' (D-11, T-2-04)."""
    source = (
        pathlib.Path(__file__).parent.parent
        / "alembic" / "versions" / "0002_documents_chunks.py"
    ).read_text(encoding="utf-8")

    assert 'ondelete="CASCADE"' in source, "ondelete=CASCADE manquant sur document_id"


def test_0002_downgrade_drops_tables_in_order() -> None:
    """downgrade() supprime chunks avant documents (contrainte FK)."""
    source = (
        pathlib.Path(__file__).parent.parent
        / "alembic" / "versions" / "0002_documents_chunks.py"
    ).read_text(encoding="utf-8")

    downgrade_section = source[source.index("def downgrade"):]
    chunks_pos = downgrade_section.index('"chunks"')
    documents_pos = downgrade_section.index('"documents"')
    assert chunks_pos < documents_pos, (
        "downgrade() doit supprimer 'chunks' avant 'documents' (contrainte FK)"
    )


# ---------------------------------------------------------------------------
# Tests migration 0003 — search_vector TSVECTOR + index GIN (plan 03-01)
# ---------------------------------------------------------------------------

def _load_migration_0003() -> object:
    migration_path = (
        pathlib.Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0003_chunks_tsvector.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0003", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def test_0003_revision_metadata() -> None:
    """0003 enchaîne correctement sur 0002."""
    module = _load_migration_0003()
    assert module.revision == "0003", f"revision attendue '0003', obtenue '{module.revision}'"  # type: ignore[attr-defined]
    assert module.down_revision == "0002", (  # type: ignore[attr-defined]
        f"down_revision doit être '0002', obtenu '{module.down_revision}'"  # type: ignore[attr-defined]
    )


def test_0003_tsvector_gin() -> None:
    """La migration 0003 contient tous les éléments requis pour FTS français (RAG-01).

    Vérifie :
    - Index GIN via API typée (postgresql_using="gin")
    - Configuration FTS française (to_tsvector('french')
    - Colonne persistée (persisted=True)
    - Gestion NULL via COALESCE (Pitfall 1)
    - Immutabilité : ::regconfig + helper IMMUTABLE (colonne GENERATED l'exige)
    - Colonne + index via API Alembic typée ; op.execute réservé au CREATE/DROP FUNCTION
    """
    source = (
        pathlib.Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0003_chunks_tsvector.py"
    ).read_text(encoding="utf-8")

    assert 'postgresql_using="gin"' in source, (
        "Index GIN manquant — utiliser postgresql_using='gin' (RAG-01)"
    )
    assert "to_tsvector('french'" in source, (
        "Configuration FTS française manquante — to_tsvector('french', ...)"
    )
    assert "persisted=True" in source, (
        "Colonne tsvector doit être STORED (persisted=True)"
    )
    assert "COALESCE" in source, (
        "COALESCE manquant — requis pour éviter NULL si headings est NULL (Pitfall 1)"
    )
    # Immutabilité requise par une colonne GENERATED (sinon "generation expression
    # is not immutable" au CREATE) : cast regconfig + wrapper IMMUTABLE de array_to_string.
    assert "::regconfig" in source, (
        "to_tsvector doit utiliser 'french'::regconfig (forme IMMUTABLE) pour colonne GENERATED"
    )
    assert "IMMUTABLE" in source, (
        "array_to_string est STABLE — l'envelopper dans un helper SQL IMMUTABLE"
    )
    # Colonne et index restent en API typée (anti-pattern : raw SQL pour ces ops).
    assert "op.add_column(" in source, "Colonne via API typée op.add_column requise"
    assert "op.create_index(" in source, "Index via API typée op.create_index requis"
    # op.execute n'est toléré QUE pour le helper fonction (aucune API typée n'existe).
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("op.execute("):
            assert (
                "_CREATE_FN" in line or "FUNCTION" in line
            ), f"op.execute raw interdit hors CREATE/DROP FUNCTION : {stripped}"


# ---------------------------------------------------------------------------
# Tests migration 0005 — messages (plan 05-01)
# ---------------------------------------------------------------------------

def _load_migration_0005() -> object:
    migration_path = (
        pathlib.Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0005_messages.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0005", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def test_0005_revision_metadata() -> None:
    """0005 enchaîne correctement sur 0004."""
    module = _load_migration_0005()
    assert module.revision == "0005", f"revision attendue '0005', obtenue '{module.revision}'"  # type: ignore[attr-defined]
    assert module.down_revision == "0004", (  # type: ignore[attr-defined]
        f"down_revision doit être '0004', obtenu '{module.down_revision}'"  # type: ignore[attr-defined]
    )


def test_0005_messages_cascade() -> None:
    """La FK conversation_id a ondelete='CASCADE' (T-05-11)."""
    source = (
        pathlib.Path(__file__).parent.parent
        / "alembic" / "versions" / "0005_messages.py"
    ).read_text(encoding="utf-8")

    assert 'ondelete="CASCADE"' in source, "ondelete=CASCADE manquant sur conversation_id"


def test_0005_index() -> None:
    """L'index ix_messages_conversation_created est défini (T-05-13)."""
    source = (
        pathlib.Path(__file__).parent.parent
        / "alembic" / "versions" / "0005_messages.py"
    ).read_text(encoding="utf-8")

    assert "ix_messages_conversation_created" in source, (
        "Index ix_messages_conversation_created manquant"
    )


# ---------------------------------------------------------------------------
# Tests migration 0008 — feedback_logs + system_config + conversations.confidence
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_migration_0008_creates_tables(db_engine) -> None:
    """Après alembic upgrade head, les tables 0008 existent avec les colonnes attendues.

    Vérifie :
    - table feedback_logs existe
    - table system_config existe
    - table conversations a une colonne confidence (Float nullable)
    """
    from sqlalchemy import inspect, text
    from sqlalchemy.ext.asyncio import AsyncConnection

    async with db_engine.connect() as conn:
        # sqlalchemy.inspect n'est pas async — on utilise run_sync
        def _check_tables(sync_conn) -> dict:
            inspector = inspect(sync_conn)
            tables = inspector.get_table_names()
            result = {
                "has_feedback_logs": "feedback_logs" in tables,
                "has_system_config": "system_config" in tables,
                "conversations_columns": [
                    c["name"] for c in inspector.get_columns("conversations")
                ],
            }
            return result

        info = await conn.run_sync(_check_tables)

    assert info["has_feedback_logs"], "Table 'feedback_logs' absente après migration 0008"
    assert info["has_system_config"], "Table 'system_config' absente après migration 0008"
    assert "confidence" in info["conversations_columns"], (
        "Colonne 'confidence' absente de la table 'conversations' après migration 0008"
    )
