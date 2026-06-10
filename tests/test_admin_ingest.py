"""Tests pour les endpoints admin d'ingestion (D-13).

Authentification X-Admin-Key : 401 sans clé, 401 mauvaise clé, 2xx avec clé valide.
Ces tests utilisent async_client (Phase 1) + admin_key (Phase 2).
"""
import pytest


class TestAuthCrawlEndpoint:
    async def test_auth_rejected_without_key(self, async_client) -> None:
        """POST /admin/ingest/crawl sans X-Admin-Key → 401."""
        # Arrange
        payload = {"url": "https://example.com", "max_pages": 10, "max_depth": 2}

        # Act
        response = await async_client.post("/admin/ingest/crawl", json=payload)

        # Assert
        assert response.status_code == 401, (
            f"Sans X-Admin-Key, doit retourner 401, got {response.status_code}"
        )

    async def test_auth_rejected_wrong_key(self, async_client) -> None:
        """POST /admin/ingest/crawl avec X-Admin-Key invalide → 401."""
        # Arrange
        payload = {"url": "https://example.com", "max_pages": 10, "max_depth": 2}

        # Act
        response = await async_client.post(
            "/admin/ingest/crawl",
            json=payload,
            headers={"X-Admin-Key": "wrong-key-totally-invalid"},
        )

        # Assert
        assert response.status_code == 401, (
            f"Avec mauvaise X-Admin-Key, doit retourner 401, got {response.status_code}"
        )

    async def test_auth_accepted_with_valid_key(
        self, async_client, admin_key, monkeypatch
    ) -> None:
        """POST /admin/ingest/crawl avec X-Admin-Key valide → != 401 (202 ou 200)."""
        # Arrange — monkeypatch enqueue pour ne pas déclencher le vrai worker
        async def _fake_enqueue(*args, **kwargs) -> str:
            return "fake-job-id"

        monkeypatch.setattr("src.routers.admin_ingest.enqueue_crawl", _fake_enqueue, raising=False)

        payload = {"url": "https://example.com", "max_pages": 10, "max_depth": 2}

        # Act
        response = await async_client.post(
            "/admin/ingest/crawl",
            json=payload,
            headers={"X-Admin-Key": admin_key},
        )

        # Assert
        assert response.status_code != 401, (
            f"Avec X-Admin-Key valide, ne doit pas retourner 401, got {response.status_code}"
        )


class TestListDocumentsEndpoint:
    async def test_list_documents_requires_key(self, async_client) -> None:
        """GET /admin/documents sans X-Admin-Key → 401."""
        # Act
        response = await async_client.get("/admin/documents")

        # Assert
        assert response.status_code == 401, (
            f"GET /admin/documents sans clé doit retourner 401, got {response.status_code}"
        )

    async def test_list_documents_rejected_wrong_key(self, async_client) -> None:
        """GET /admin/documents avec mauvaise X-Admin-Key → 401."""
        # Act
        response = await async_client.get(
            "/admin/documents",
            headers={"X-Admin-Key": "bad-key"},
        )

        # Assert
        assert response.status_code == 401


class TestUploadEndpoint:
    async def test_upload_requires_key(self, async_client) -> None:
        """POST /admin/ingest/upload sans X-Admin-Key → 401."""
        # Act
        response = await async_client.post(
            "/admin/ingest/upload",
            files={"file": ("doc.md", b"# test", "text/markdown")},
        )

        # Assert
        assert response.status_code == 401
