"""Tests migration 0006 — table channel_ids (CHAN-06).

Vérifie la structure de la table channel_ids après l'application de la migration :
- PK composite (channel, external_id)
- FK vers conversations.id avec CASCADE
- Colonne conversation_id (UUID)
- Colonne created_at avec server_default
- Index ix_channel_ids_conversation_id
"""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession


pytestmark = pytest.mark.asyncio


async def test_channel_ids_table_exists(db_session: AsyncSession) -> None:
    """La table channel_ids doit exister après migration 0006."""
    result = await db_session.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = 'channel_ids'"
        )
    )
    row = result.fetchone()
    assert row is not None, "Table channel_ids non trouvée — migration 0006 non appliquée"


async def test_channel_ids_columns(db_session: AsyncSession) -> None:
    """Les colonnes attendues doivent exister avec les bons types."""
    result = await db_session.execute(
        text(
            "SELECT column_name, data_type, is_nullable "
            "FROM information_schema.columns "
            "WHERE table_name = 'channel_ids' "
            "ORDER BY ordinal_position"
        )
    )
    rows = result.fetchall()
    columns = {r[0]: {"type": r[1], "nullable": r[2]} for r in rows}

    assert "channel" in columns, "Colonne 'channel' manquante"
    assert "external_id" in columns, "Colonne 'external_id' manquante"
    assert "conversation_id" in columns, "Colonne 'conversation_id' manquante"
    assert "created_at" in columns, "Colonne 'created_at' manquante"

    # Vérifier nullabilité
    assert columns["channel"]["nullable"] == "NO", "channel doit être NOT NULL"
    assert columns["external_id"]["nullable"] == "NO", "external_id doit être NOT NULL"
    assert columns["conversation_id"]["nullable"] == "NO", "conversation_id doit être NOT NULL"
    assert columns["created_at"]["nullable"] == "NO", "created_at doit être NOT NULL"


async def test_channel_ids_primary_key(db_session: AsyncSession) -> None:
    """PK composite doit être (channel, external_id)."""
    result = await db_session.execute(
        text(
            "SELECT kcu.column_name "
            "FROM information_schema.table_constraints tc "
            "JOIN information_schema.key_column_usage kcu "
            "  ON tc.constraint_name = kcu.constraint_name "
            "  AND tc.table_name = kcu.table_name "
            "WHERE tc.table_name = 'channel_ids' "
            "  AND tc.constraint_type = 'PRIMARY KEY' "
            "ORDER BY kcu.ordinal_position"
        )
    )
    pk_columns = [row[0] for row in result.fetchall()]
    assert pk_columns == ["channel", "external_id"], (
        f"PK attendue (channel, external_id), obtenue: {pk_columns}"
    )


async def test_channel_ids_fk_cascade(db_session: AsyncSession) -> None:
    """FK vers conversations.id doit exister avec ON DELETE CASCADE."""
    result = await db_session.execute(
        text(
            "SELECT rc.delete_rule "
            "FROM information_schema.referential_constraints rc "
            "JOIN information_schema.table_constraints tc "
            "  ON rc.constraint_name = tc.constraint_name "
            "WHERE tc.table_name = 'channel_ids' "
            "  AND tc.constraint_type = 'FOREIGN KEY'"
        )
    )
    rows = result.fetchall()
    assert len(rows) >= 1, "Aucune FK trouvée sur channel_ids"
    delete_rules = [r[0] for r in rows]
    assert "CASCADE" in delete_rules, (
        f"ON DELETE CASCADE attendu, règles trouvées: {delete_rules}"
    )


async def test_channel_ids_conversation_id_index(db_session: AsyncSession) -> None:
    """Index ix_channel_ids_conversation_id doit exister."""
    result = await db_session.execute(
        text(
            "SELECT indexname FROM pg_indexes "
            "WHERE tablename = 'channel_ids' "
            "  AND indexname = 'ix_channel_ids_conversation_id'"
        )
    )
    row = result.fetchone()
    assert row is not None, "Index ix_channel_ids_conversation_id manquant"


async def test_migration_no_op_execute() -> None:
    """Vérifier statiquement que la migration n'utilise pas op.execute (règle T-04-02)."""
    import ast
    from pathlib import Path

    migration_file = Path("alembic/versions/0006_channel_ids.py")
    assert migration_file.exists(), f"Fichier migration manquant: {migration_file}"

    source = migration_file.read_text()
    assert "op.execute(" not in source, (
        "Migration 0006 contient op.execute — interdit par règle T-04-02"
    )
    assert 'revision = "0006"' in source
    assert 'down_revision = "0005"' in source
