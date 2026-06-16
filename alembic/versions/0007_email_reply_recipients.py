"""Table email_reply_recipients — DB-backed reply recipient store (anchor → sender) (CHAN-07).

Revision ID: 0007
Revises: 0006
Create Date: 2026-06-16

Stocke l'adresse expéditeur inbound keyed par thread anchor pour la résolution To: en send_reply.
anchor (PK) : thread anchor (In-Reply-To si présent, sinon Message-ID) — PII, jamais loggué.
Migration 100% API typée — aucun op.execute (règle projet T-04-02).
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_reply_recipients",
        sa.Column("anchor", sa.Text(), nullable=False),
        sa.Column("recipient", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("anchor"),
    )


def downgrade() -> None:
    op.drop_table("email_reply_recipients")
