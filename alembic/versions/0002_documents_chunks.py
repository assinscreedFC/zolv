"""Tables documents et chunks avec index HNSW cosine dim 1024.

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-10
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

# Identifiants de révision
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column(
            "id",
            sa.UUID,
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("source_type", sa.String(20), nullable=False),  # "crawl" | "upload"
        sa.Column("source_url", sa.Text, nullable=True),
        sa.Column("filename", sa.Text, nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),  # SHA-256, upsert D-10
        sa.Column("title", sa.Text, nullable=True),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),  # D-08
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    # Index partiel sur source_url (unique si présent) — D-10 upsert par URL
    op.create_index(
        "ix_documents_source_url",
        "documents",
        ["source_url"],
        unique=True,
        postgresql_where=sa.text("source_url IS NOT NULL"),
    )
    # Index composite filename+hash pour upsert upload — D-10
    op.create_index(
        "ix_documents_filename_hash",
        "documents",
        ["filename", "content_hash"],
        postgresql_where=sa.text("filename IS NOT NULL"),
    )

    op.create_table(
        "chunks",
        sa.Column(
            "id",
            sa.UUID,
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "document_id",
            sa.UUID,
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),  # T-2-04, D-11
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("page_no", sa.Integer, nullable=True),
        sa.Column("headings", sa.ARRAY(sa.Text), nullable=True),
        sa.Column("vector", Vector(1024), nullable=True),  # D-03, T-2-06
    )
    # Index HNSW cosine — D-03, paramètres m=16 ef_construction=64 (bon compromis v0)
    # NE PAS utiliser op.execute(text("CREATE INDEX...")) raw (anti-pattern RESEARCH.md)
    op.create_index(
        "ix_chunks_vector_hnsw",
        "chunks",
        [sa.text("vector")],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"vector": "vector_cosine_ops"},
    )
    op.create_index("ix_chunks_document_id", "chunks", ["document_id"])


def downgrade() -> None:
    # Ordre inverse — chunks avant documents (contrainte FK)
    op.drop_index("ix_chunks_document_id", table_name="chunks")
    op.drop_index("ix_chunks_vector_hnsw", table_name="chunks")
    op.drop_table("chunks")
    op.drop_index("ix_documents_filename_hash", table_name="documents")
    op.drop_index("ix_documents_source_url", table_name="documents")
    op.drop_table("documents")
