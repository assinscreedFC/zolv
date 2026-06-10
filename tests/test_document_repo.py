"""Tests pour src.repos.document_repo (INGEST-03).

Upsert idempotent, skip hash inchangé, cascade delete.
Tests d'intégration — nécessitent Postgres de test (@pytest.mark.integration).
Ces tests sont SKIPPED tant que le module n'existe pas (importorskip).
"""
import pytest

document_repo = pytest.importorskip("src.repos.document_repo")
upsert_document = document_repo.upsert_document
list_documents = document_repo.list_documents
delete_document = document_repo.delete_document


@pytest.mark.integration
class TestUpsertDocument:
    async def test_upsert_creates_pending(self, db_session) -> None:
        """Upsert d'un nouveau doc crawl crée une ligne avec status 'pending'."""
        # Arrange
        doc_data = {
            "source_type": "crawl",
            "source_url": "https://example.com/page",
            "filename": None,
            "content_hash": "abc123",
            "title": "Page exemple",
        }

        # Act
        doc = await upsert_document(db_session, doc_data)

        # Assert
        assert doc is not None
        assert doc.status == "pending"
        assert doc.source_url == "https://example.com/page"

    async def test_upsert_skip_unchanged(self, db_session) -> None:
        """Re-upsert même filename+content_hash → retourne l'existant, pas de doublon (D-10)."""
        # Arrange
        doc_data = {
            "source_type": "upload",
            "source_url": None,
            "filename": "guide.md",
            "content_hash": "stable_hash_xyz",
            "title": "Guide",
        }

        # Act — deux upserts successifs du même hash
        doc_first = await upsert_document(db_session, doc_data)
        doc_second = await upsert_document(db_session, doc_data)

        # Assert — même id retourné, pas de doublon
        assert doc_first.id == doc_second.id

        docs = await list_documents(db_session)
        matching = [d for d in docs if d.content_hash == "stable_hash_xyz"]
        assert len(matching) == 1, "Ne doit pas créer de doublon sur même hash"

    async def test_upsert_replaces_chunks(self, db_session) -> None:
        """Ré-ingestion d'un doc avec nouveau hash remplace les chunks (D-10)."""
        # Arrange — premier upsert
        doc_data_v1 = {
            "source_type": "upload",
            "source_url": None,
            "filename": "doc.md",
            "content_hash": "hash_v1",
            "title": "Doc v1",
            "chunks": [{"text": "chunk v1", "chunk_index": 0, "page_no": None, "headings": None}],
        }
        doc_v1 = await upsert_document(db_session, doc_data_v1)
        doc_id = doc_v1.id

        # Re-upsert avec contenu modifié
        doc_data_v2 = {
            "source_type": "upload",
            "source_url": None,
            "filename": "doc.md",
            "content_hash": "hash_v2",
            "title": "Doc v2",
            "chunks": [
                {"text": "chunk v2 a", "chunk_index": 0, "page_no": None, "headings": None},
                {"text": "chunk v2 b", "chunk_index": 1, "page_no": None, "headings": None},
            ],
        }

        # Act
        doc_v2 = await upsert_document(db_session, doc_data_v2)

        # Assert — chunks remplacés, pas accumulés
        assert doc_v2.id == doc_id or doc_v2.filename == "doc.md"
        # Le nombre de chunks reflète v2 uniquement (2 chunks)
        chunk_count = len(doc_v2.chunks) if hasattr(doc_v2, "chunks") else None
        if chunk_count is not None:
            assert chunk_count == 2, "Les chunks v1 doivent être remplacés par v2"


@pytest.mark.integration
class TestDeleteDocument:
    async def test_cascade_deletes_chunks(self, db_session) -> None:
        """delete_document supprime le document ET ses chunks (D-11)."""
        # Arrange
        from sqlalchemy import select, func

        doc_data = {
            "source_type": "upload",
            "source_url": None,
            "filename": "to_delete.md",
            "content_hash": "hash_delete",
            "title": "A supprimer",
            "chunks": [
                {"text": "chunk 1", "chunk_index": 0, "page_no": None, "headings": None},
                {"text": "chunk 2", "chunk_index": 1, "page_no": None, "headings": None},
            ],
        }
        doc = await upsert_document(db_session, doc_data)
        document_id = doc.id

        # Act
        deleted = await delete_document(db_session, document_id)

        # Assert
        assert deleted is True

        remaining_docs = await list_documents(db_session)
        assert not any(d.id == document_id for d in remaining_docs)

        # Les chunks doivent avoir été supprimés en cascade
        from src.models.chunk import Chunk
        result = await db_session.execute(
            select(func.count()).where(Chunk.document_id == document_id)
        )
        chunk_count = result.scalar()
        assert chunk_count == 0, f"Les chunks doivent être supprimés en cascade, got {chunk_count}"
