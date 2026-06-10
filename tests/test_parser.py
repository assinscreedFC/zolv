"""Tests pour src.ingestion.parser (INGEST-02).

Parsing PDF/DOCX/MD via Docling.
Ces tests sont SKIPPED tant que le module n'existe pas (importorskip).
"""
import os
import tempfile
import pytest

parser = pytest.importorskip("src.ingestion.parser")
parse_to_chunks = parser.parse_to_chunks


class TestParseMarkdown:
    @pytest.mark.integration
    def test_parse_markdown_returns_chunks(self) -> None:
        """parse_to_chunks sur .md retourne une liste non vide avec les clés requises."""
        # Arrange
        content = "# Titre\n\nPremier paragraphe.\n\n## Section\n\nDeuxième paragraphe.\n"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            tmp_path = f.name

        try:
            # Act
            chunks: list[dict] = parse_to_chunks(tmp_path, "doc.md")

            # Assert
            assert len(chunks) > 0
            for chunk in chunks:
                assert "text" in chunk, "chunk doit avoir la clé 'text'"
                assert "chunk_index" in chunk, "chunk doit avoir la clé 'chunk_index'"
                assert isinstance(chunk["text"], str)
                assert isinstance(chunk["chunk_index"], int)
        finally:
            os.unlink(tmp_path)

    @pytest.mark.integration
    def test_parse_markdown_chunk_index_sequential(self) -> None:
        """Les chunk_index sont séquentiels (0, 1, 2, ...)."""
        # Arrange
        content = "\n\n".join(f"Paragraphe {i}." for i in range(5))
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            tmp_path = f.name

        try:
            # Act
            chunks: list[dict] = parse_to_chunks(tmp_path, "doc.md")

            # Assert
            indices = [c["chunk_index"] for c in chunks]
            assert indices == list(range(len(chunks)))
        finally:
            os.unlink(tmp_path)


class TestParsePdf:
    @pytest.mark.integration
    @pytest.mark.skipif(
        not os.path.exists(os.environ.get("TEST_PDF_PATH", "")),
        reason="TEST_PDF_PATH not set or file absent",
    )
    def test_parse_pdf_has_required_keys(self) -> None:
        """parse_to_chunks sur PDF retourne chunks avec headings et page_no (peuvent être None)."""
        # Arrange
        pdf_path = os.environ["TEST_PDF_PATH"]

        # Act
        chunks: list[dict] = parse_to_chunks(pdf_path, "document.pdf")

        # Assert
        assert len(chunks) > 0
        for chunk in chunks:
            assert "text" in chunk
            assert "chunk_index" in chunk
            assert "headings" in chunk, "chunk PDF doit avoir la clé 'headings'"
            assert "page_no" in chunk, "chunk PDF doit avoir la clé 'page_no'"
            # headings et page_no peuvent être None (document sans structure)
            assert chunk["headings"] is None or isinstance(chunk["headings"], list)
            assert chunk["page_no"] is None or isinstance(chunk["page_no"], int)


class TestParseDocx:
    @pytest.mark.integration
    @pytest.mark.skipif(
        not os.path.exists(os.environ.get("TEST_DOCX_PATH", "")),
        reason="TEST_DOCX_PATH not set or file absent",
    )
    def test_parse_docx_has_required_keys(self) -> None:
        """parse_to_chunks sur DOCX retourne chunks avec headings et page_no (peuvent être None)."""
        # Arrange
        docx_path = os.environ["TEST_DOCX_PATH"]

        # Act
        chunks: list[dict] = parse_to_chunks(docx_path, "document.docx")

        # Assert
        assert len(chunks) > 0
        for chunk in chunks:
            assert "text" in chunk
            assert "chunk_index" in chunk
            assert "headings" in chunk
            assert "page_no" in chunk
            assert chunk["headings"] is None or isinstance(chunk["headings"], list)
            assert chunk["page_no"] is None or isinstance(chunk["page_no"], int)
