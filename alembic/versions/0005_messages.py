"""Table messages — historique conversation + inbox humaine (HAND-01, HAND-02).

Revision ID: 0005
Revises: 0004
Create Date: 2026-06-11

Chaque message appartient à une conversation (FK CASCADE).
role ∈ {user, assistant, human} — documentaire, pas de CHECK constraint.
Index composite (conversation_id, created_at) pour lecture triée inbox + widget resume.

Migration 100% API typée — aucun op.execute (règle projet T-04-02, T-05-11).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "messages",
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
        sa.Column(
            "role",
            sa.String(20),
            nullable=False,
        ),  # ∈ {user, assistant, human} — documentaire
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    # Index pour lecture triée par conversation (inbox + widget resume)
    op.create_index(
        "ix_messages_conversation_created",
        "messages",
        ["conversation_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_messages_conversation_created", table_name="messages")
    op.drop_table("messages")
