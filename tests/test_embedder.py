"""Tests pour src.ingestion.embedder (INGEST-03).

Dimension des vecteurs (1024) et batchage en un seul appel réseau.
Ces tests sont SKIPPED tant que le module n'existe pas (importorskip).
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

embedder = pytest.importorskip("src.ingestion.embedder")
embed_texts = embedder.embed_texts


class TestEmbedDim:
    @pytest.mark.asyncio
    async def test_embed_dim_returns_1024_dimensions(self) -> None:
        """embed_texts retourne des vecteurs de dimension 1024."""
        # Arrange — mock AsyncOpenAI.embeddings.create
        mock_embedding_0 = MagicMock()
        mock_embedding_0.embedding = [0.1] * 1024
        mock_embedding_1 = MagicMock()
        mock_embedding_1.embedding = [0.2] * 1024

        mock_response = MagicMock()
        mock_response.data = [mock_embedding_0, mock_embedding_1]

        mock_create = AsyncMock(return_value=mock_response)

        with patch("src.ingestion.embedder.AsyncOpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_client.embeddings.create = mock_create
            mock_cls.return_value = mock_client

            # Act
            vectors: list[list[float]] = await embed_texts(["text a", "text b"])

        # Assert
        assert len(vectors) == 2
        for v in vectors:
            assert len(v) == 1024, f"vecteur doit avoir dim 1024, got {len(v)}"

    @pytest.mark.asyncio
    async def test_embed_returns_list_of_lists(self) -> None:
        """embed_texts retourne list[list[float]]."""
        # Arrange
        mock_embedding = MagicMock()
        mock_embedding.embedding = [0.0] * 1024

        mock_response = MagicMock()
        mock_response.data = [mock_embedding]

        mock_create = AsyncMock(return_value=mock_response)

        with patch("src.ingestion.embedder.AsyncOpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_client.embeddings.create = mock_create
            mock_cls.return_value = mock_client

            # Act
            vectors: list[list[float]] = await embed_texts(["single text"])

        # Assert
        assert isinstance(vectors, list)
        assert isinstance(vectors[0], list)
        assert all(isinstance(x, float) for x in vectors[0])


class TestEmbedBatch:
    @pytest.mark.asyncio
    async def test_embed_batch_single_network_call(self) -> None:
        """Un seul appel réseau (create) pour N textes (pas N appels)."""
        # Arrange
        texts = ["text a", "text b", "text c", "text d"]
        mock_embeddings = [MagicMock(embedding=[0.0] * 1024) for _ in texts]

        mock_response = MagicMock()
        mock_response.data = mock_embeddings

        mock_create = AsyncMock(return_value=mock_response)

        with patch("src.ingestion.embedder.AsyncOpenAI") as mock_cls:
            mock_client = MagicMock()
            mock_client.embeddings.create = mock_create
            mock_cls.return_value = mock_client

            # Act
            await embed_texts(texts)

        # Assert — create appelé exactement une fois pour tout le batch
        assert mock_create.call_count == 1, (
            f"embed_texts doit faire 1 appel réseau pour {len(texts)} textes, "
            f"got {mock_create.call_count}"
        )
