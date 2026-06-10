"""Tests introspectifs pour src.models.document et src.models.chunk (INGEST-03).

Vérifient la présence des colonnes requises sur les modèles SQLAlchemy.
Ces tests sont SKIPPED tant que le module n'existe pas (importorskip).
"""
import pytest

models_doc = pytest.importorskip("src.models.document")
Document = models_doc.Document

models_chunk = pytest.importorskip("src.models.chunk")
Chunk = models_chunk.Chunk


class TestDocumentModel:
    def test_document_has_required_columns(self) -> None:
        """Document possède toutes les colonnes du schéma cible."""
        # Arrange
        expected_columns = {
            "id",
            "source_type",
            "source_url",
            "filename",
            "content_hash",
            "title",
            "status",
            "error_message",
        }

        # Act
        actual_columns = set(Document.__table__.columns.keys())

        # Assert
        missing = expected_columns - actual_columns
        assert not missing, f"Colonnes manquantes sur Document : {missing}"

    def test_document_status_column_exists(self) -> None:
        """La colonne 'status' est bien présente (D-08 statut pipeline)."""
        # Act & Assert
        assert "status" in Document.__table__.columns.keys()

    def test_document_content_hash_column_exists(self) -> None:
        """La colonne 'content_hash' est présente (D-10 upsert idempotent)."""
        # Act & Assert
        assert "content_hash" in Document.__table__.columns.keys()


class TestChunkModel:
    def test_chunk_has_required_columns(self) -> None:
        """Chunk possède toutes les colonnes du schéma cible incluant vector."""
        # Arrange
        expected_columns = {
            "document_id",
            "text",
            "chunk_index",
            "page_no",
            "headings",
            "vector",
        }

        # Act
        actual_columns = set(Chunk.__table__.columns.keys())

        # Assert
        missing = expected_columns - actual_columns
        assert not missing, f"Colonnes manquantes sur Chunk : {missing}"

    def test_chunk_has_document_id_foreign_key(self) -> None:
        """Chunk.document_id est une clé étrangère vers Document (cascade delete D-11)."""
        # Act
        fk_columns = {
            col.name
            for col in Chunk.__table__.columns
            if col.foreign_keys
        }

        # Assert
        assert "document_id" in fk_columns, "document_id doit être une FK"
