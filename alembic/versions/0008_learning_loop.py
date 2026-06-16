"""Tables feedback_logs + system_config + conversations.confidence (Phase 12 — LEARN-01..04).

Revision ID: 0008
Revises: 0007
Create Date: 2026-06-16

feedback_logs : corrections opérateur en attente de gate faithfulness.
system_config : seuil auto-send rechargeable à chaud (single-row id=1).
conversations.confidence : confidence persistée lors du auto_sent (source EWMA LEARN-03).

Migration 100% API typée — aucun op.execute sauf seed system_config (Pitfall 6).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Table feedback_logs — corrections opérateur (LEARN-01)
    op.create_table(
        "feedback_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("original_question", sa.Text(), nullable=False),
        sa.Column("corrected_answer", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column("faithfulness_score", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_feedback_logs_conversation_id",
        "feedback_logs",
        ["conversation_id"],
    )

    # 2. Table system_config — seuil auto-send single-row (LEARN-04)
    op.create_table(
        "system_config",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "auto_send_threshold",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.85"),
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Seed de la row singleton id=1 (Pitfall 6 — ON CONFLICT DO NOTHING)
    op.execute(
        sa.text(
            "INSERT INTO system_config (id, auto_send_threshold) "
            "VALUES (1, 0.85) ON CONFLICT DO NOTHING"
        )
    )

    # 3. Colonne confidence sur conversations (LEARN-03 source de données)
    op.add_column(
        "conversations",
        sa.Column("confidence", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    # Inverse : confidence → system_config → feedback_logs
    op.drop_column("conversations", "confidence")
    op.drop_table("system_config")
    op.drop_index("ix_feedback_logs_conversation_id", table_name="feedback_logs")
    op.drop_table("feedback_logs")
