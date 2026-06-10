"""Colonne search_vector TSVECTOR générée + index GIN pour FTS français (RAG-01).

Revision ID: 0003
Revises: 0002
Create Date: 2026-06-10

La colonne est GENERATED ALWAYS AS (...) STORED — Postgres la maintient
automatiquement à chaque INSERT/UPDATE. Aucun trigger externe requis (PG 12+).

Expression pondérée :
  - headings (poids B) : array_to_string converti + setweight
  - text (poids D) : contenu principal
  COALESCE évite NULL si headings est NULL (Pitfall 1 — NULL propagation).

Anti-pattern évité : PAS de raw SQL op.execute — API Alembic typée uniquement.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSVECTOR

# Identifiants de révision
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# Expression tsvector pondérée : headings (B) + text (D), langue française
# COALESCE évite la NULL-propagation si headings est NULL (Pitfall 1)
_TSVECTOR_EXPR = (
    "setweight(to_tsvector('french', COALESCE(array_to_string(headings, ' '), '')), 'B') "
    "|| setweight(to_tsvector('french', COALESCE(text, '')), 'D')"
)


def upgrade() -> None:
    # Colonne générée persistée — persisted=True = STORED (PG 12+)
    # L'expression est statique : aucun input utilisateur, pas d'injection possible (T-03-01)
    op.add_column(
        "chunks",
        sa.Column(
            "search_vector",
            TSVECTOR,
            sa.Computed(_TSVECTOR_EXPR, persisted=True),
            nullable=True,
        ),
    )
    # Index GIN sur la colonne Computed — API typée, postgresql_using="gin"
    # NE PAS utiliser op.execute raw (anti-pattern projet, voir 0002_documents_chunks.py)
    op.create_index(
        "ix_chunks_search_vector_gin",
        "chunks",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    # Ordre inverse : index avant colonne
    op.drop_index("ix_chunks_search_vector_gin", table_name="chunks")
    op.drop_column("chunks", "search_vector")
