"""Colonne search_vector TSVECTOR générée + index GIN pour FTS français (RAG-01).

Revision ID: 0003
Revises: 0002
Create Date: 2026-06-10

La colonne est GENERATED ALWAYS AS (...) STORED — Postgres la maintient
automatiquement à chaque INSERT/UPDATE. Aucun trigger externe requis (PG 12+).

Expression pondérée :
  - headings (poids B) : array → texte joint (helper immutable) + setweight
  - text (poids D) : contenu principal
  COALESCE évite NULL si headings est NULL (Pitfall 1 — NULL propagation).

Immutabilité (requise par une colonne GENERATED) :
  - to_tsvector('french'::regconfig, …) — le cast regconfig sélectionne la forme
    IMMUTABLE ; la forme config-texte to_tsvector('french', …) n'est que STABLE.
  - array_to_string() est STABLE → interdit. On l'enveloppe dans un helper SQL
    déclaré IMMUTABLE (zolv_immutable_array_to_string).
  Sans ces deux corrections : "generation expression is not immutable" au CREATE.

op.execute est utilisé uniquement pour CREATE/DROP FUNCTION (aucune API Alembic
typée n'existe pour les fonctions). Le reste reste en API typée.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSVECTOR

# Identifiants de révision
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# Helper SQL IMMUTABLE : array_to_string natif est STABLE et ne peut donc pas
# servir dans une colonne GENERATED. PARALLEL SAFE car pur calcul sur ses args.
_FN_NAME = "zolv_immutable_array_to_string"
_CREATE_FN = f"""
CREATE OR REPLACE FUNCTION {_FN_NAME}(arr text[], sep text)
RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT array_to_string(arr, sep)
$$;
"""

# Expression tsvector pondérée : headings (B) + text (D), langue française
# COALESCE évite la NULL-propagation si headings est NULL (Pitfall 1)
_TSVECTOR_EXPR = (
    f"setweight(to_tsvector('french'::regconfig, COALESCE({_FN_NAME}(headings, ' '), '')), 'B') "
    "|| setweight(to_tsvector('french'::regconfig, COALESCE(text, '')), 'D')"
)


def upgrade() -> None:
    # Helper immutable d'abord — la colonne générée en dépend
    op.execute(_CREATE_FN)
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
    # Ordre inverse : index → colonne → fonction (la colonne dépend de la fonction)
    op.drop_index("ix_chunks_search_vector_gin", table_name="chunks")
    op.drop_column("chunks", "search_vector")
    op.execute(f"DROP FUNCTION IF EXISTS {_FN_NAME}(text[], text)")
