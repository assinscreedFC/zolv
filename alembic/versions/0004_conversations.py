"""Table conversations — thread LangGraph + état décision agent (AGENT-04, GA1).

Revision ID: 0004
Revises: 0003
Create Date: 2026-06-11

Chaque conversation correspond à un thread LangGraph (id = thread_id checkpointer).
status ∈ {open, auto_sent, escalated} — évolue dans le nœud decide (GA4).
draft = TEXT nullable — persiste le brouillon pour reprise humaine Phase 5.

Migration 100% API typée — aucun op.execute (règle projet T-04-02).
PK UUID générée côté serveur via gen_random_uuid() (même pattern que documents/chunks).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'open'"),
        ),
        sa.Column(
            "channel",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'admin'"),
        ),
        sa.Column(
            "draft",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("conversations")
