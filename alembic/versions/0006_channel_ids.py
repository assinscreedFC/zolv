"""Table channel_ids — threading map (channel, external_id) → conversation_id (CHAN-06).

Revision ID: 0006
Revises: 0005
Create Date: 2026-06-13

Composite PK (channel, external_id) = O(1) lookup for returning customers.
FK CASCADE: deleting a conversation removes all its channel mappings.
Migration 100% API typée — aucun op.execute (règle projet T-04-02).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "channel_ids",
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("channel", "external_id"),
    )
    # Index sur conversation_id pour lookup inverse (trouver tous les canaux d'une conversation)
    op.create_index(
        "ix_channel_ids_conversation_id",
        "channel_ids",
        ["conversation_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_channel_ids_conversation_id", table_name="channel_ids")
    op.drop_table("channel_ids")
