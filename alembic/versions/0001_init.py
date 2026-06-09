"""Baseline — active l'extension pgvector.

Revision ID: 0001
Revises:
Create Date: 2026-06-09
"""

from alembic import op
from sqlalchemy import text

# Identifiants de révision
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Activation idempotente de pgvector — IF NOT EXISTS est crucial (Pitfall 2 / T-02-02).
    # alembic upgrade head peut être relancé par Compose sans erreur.
    op.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


def downgrade() -> None:
    op.execute(text("DROP EXTENSION IF EXISTS vector"))
