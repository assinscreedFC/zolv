"""Tests pour le pipeline d'ingestion parse→chunk→embed→index (INGEST-02/03).

Tests d'intégration — nécessitent Postgres de test.
Ces tests sont SKIPPED tant que le module n'existe pas (importorskip).
"""
import os
import tempfile
import pytest

pipeline_mod = pytest.importorskip("src.ingestion.pipeline")
run_pipeline_upload = pipeline_mod.run_pipeline_upload
_produce_chunks = pipeline_mod._produce_chunks
_chunk_crawl_page = pipeline_mod._chunk_crawl_page


@pytest.mark.integration
class TestPipelineUpload:
    async def test_pipeline_upload_indexes_document(
        self, db_session, fake_embed, monkeypatch
    ) -> None:
        """Pipeline upload : status passe à 'indexed', chunks créés avec vector non-null."""
        # Arrange — monkeypatch embed_texts avec fake_embed (vecteurs zéro)
        monkeypatch.setattr("src.ingestion.embedder.embed_texts", fake_embed)

        content = "# Guide\n\nContenu de test pour l'ingestion.\n\n## Section\n\nAutre paragraphe.\n"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            tmp_path = f.name

        try:
            # Act
            doc = await run_pipeline_upload(
                db_session=db_session,
                file_path=tmp_path,
                filename="guide.md",
            )

            # Assert — statut indexed
            assert doc.status == "indexed", (
                f"Document doit être 'indexed' après pipeline, got '{doc.status}'"
            )

            # Assert — chunks créés avec vector non-null
            assert hasattr(doc, "chunks") and len(doc.chunks) > 0, (
                "Le pipeline doit créer au moins un chunk"
            )
            for chunk in doc.chunks:
                assert chunk.vector is not None, "Chaque chunk doit avoir un vecteur"
                assert len(chunk.vector) == 1024, (
                    f"Vecteur doit avoir dim 1024, got {len(chunk.vector)}"
                )
        finally:
            os.unlink(tmp_path)

    async def test_pipeline_failure_sets_failed(
        self, db_session, monkeypatch
    ) -> None:
        """Si le parsing lève, le document passe à status 'failed' + error_message non vide (D-08)."""
        # Arrange — monkeypatch parse_to_chunks pour lever une exception
        def _failing_parse(file_path: str, filename: str) -> list[dict]:
            raise ValueError("Fichier corrompu ou format non supporté")

        monkeypatch.setattr("src.ingestion.parser.parse_to_chunks", _failing_parse)

        content = "dummy content"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            tmp_path = f.name

        try:
            # Act
            doc = await run_pipeline_upload(
                db_session=db_session,
                file_path=tmp_path,
                filename="broken.md",
            )

            # Assert
            assert doc.status == "failed", (
                f"Document doit être 'failed' si parsing échoue, got '{doc.status}'"
            )
            assert doc.error_message, "error_message doit être non vide après échec"
        finally:
            os.unlink(tmp_path)


class TestProduceChunks:
    """Tests unitaires pour _produce_chunks et _chunk_crawl_page (pas de DB)."""

    def test_crawl_page_chunks_paragraphs(self) -> None:
        """_chunk_crawl_page découpe le texte en paragraphes par double saut de ligne."""
        source = {
            "type": "crawl_page",
            "url": "https://example.com",
            "title": "Test",
            "text": "Premier paragraphe.\n\nDeuxième paragraphe.\n\nTroisième.",
        }
        chunks = _chunk_crawl_page(source)
        assert len(chunks) == 3
        assert chunks[0]["text"] == "Premier paragraphe."
        assert chunks[0]["chunk_index"] == 0
        assert chunks[1]["chunk_index"] == 1

    def test_crawl_page_empty_text_returns_no_chunks(self) -> None:
        """_chunk_crawl_page retourne [] si le texte est vide."""
        source = {"type": "crawl_page", "url": "https://example.com", "text": ""}
        chunks = _chunk_crawl_page(source)
        assert chunks == []

    def test_crawl_page_missing_text_returns_no_chunks(self) -> None:
        """_chunk_crawl_page retourne [] si text est absent."""
        source = {"type": "crawl_page", "url": "https://example.com"}
        chunks = _chunk_crawl_page(source)
        assert chunks == []

    def test_crawl_page_long_paragraph_truncated(self) -> None:
        """_chunk_crawl_page tronque les paragraphes > 2000 chars."""
        long_text = "x" * 3000
        source = {"type": "crawl_page", "url": "https://example.com", "text": long_text}
        chunks = _chunk_crawl_page(source)
        assert len(chunks) == 1
        assert len(chunks[0]["text"]) == 2000

    def test_produce_chunks_crawl_page_type(self) -> None:
        """_produce_chunks délègue à _chunk_crawl_page pour type crawl_page."""
        source = {
            "type": "crawl_page",
            "url": "https://example.com",
            "title": "Page",
            "text": "Contenu de la page.",
        }
        chunks = _produce_chunks(source)
        assert len(chunks) == 1
        assert chunks[0]["text"] == "Contenu de la page."

    def test_produce_chunks_unknown_type_raises(self) -> None:
        """_produce_chunks lève ValueError pour un type inconnu."""
        source = {"type": "unknown_type"}
        with pytest.raises(ValueError, match="Type de source inconnu"):
            _produce_chunks(source)
