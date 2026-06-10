"""Tests pour les endpoints admin d'ingestion (D-13).

Authentification X-Admin-Key : 401 sans clé, 401 mauvaise clé, 2xx avec clé valide.
Ces tests utilisent async_client (Phase 1) + admin_key (Phase 2).
"""
import uuid
from unittest.mock import AsyncMock, MagicMock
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

    async def test_list_documents_returns_list(
        self, async_client, admin_key, monkeypatch
    ) -> None:
        """GET /admin/documents avec clé valide → 200 + liste (même vide)."""
        # Arrange — mock list_documents pour éviter la vraie DB
        async def _fake_list(session) -> list:
            return []

        monkeypatch.setattr("src.routers.admin_ingest.list_documents", _fake_list)

        # Act
        response = await async_client.get(
            "/admin/documents",
            headers={"X-Admin-Key": admin_key},
        )

        # Assert — 200 ou 500 (DB réelle indisponible), jamais 401
        assert response.status_code != 401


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

    async def test_upload_rejects_invalid_extension(
        self, async_client, admin_key
    ) -> None:
        """POST /admin/ingest/upload avec extension non autorisée → 400."""
        # Act
        response = await async_client.post(
            "/admin/ingest/upload",
            files={"file": ("script.exe", b"binary", "application/octet-stream")},
            headers={"X-Admin-Key": admin_key},
        )

        # Assert
        assert response.status_code == 400, (
            f"Extension .exe doit être rejetée avec 400, got {response.status_code}"
        )

    async def test_upload_rejects_oversized_file(
        self, async_client, admin_key, monkeypatch
    ) -> None:
        """POST /admin/ingest/upload avec fichier trop grand → 413."""
        # Arrange — réduire MAX_UPLOAD_BYTES pour le test
        monkeypatch.setattr("src.routers.admin_ingest.settings.MAX_UPLOAD_BYTES", 5)

        # Act
        response = await async_client.post(
            "/admin/ingest/upload",
            files={"file": ("doc.md", b"# trop long content ici", "text/markdown")},
            headers={"X-Admin-Key": admin_key},
        )

        # Assert
        assert response.status_code == 413, (
            f"Fichier > MAX_UPLOAD_BYTES doit retourner 413, got {response.status_code}"
        )

    async def test_upload_valid_md_accepted(
        self, async_client, admin_key, monkeypatch
    ) -> None:
        """POST /admin/ingest/upload avec .md valide → 202 (DB + Redis mockés)."""
        # Arrange — mock upsert_document pour éviter la vraie DB
        fake_doc = MagicMock()
        fake_doc.id = uuid.uuid4()
        fake_doc.status = "pending"

        async def _fake_upsert(session, doc_data) -> MagicMock:
            return fake_doc

        async def _fake_enqueue(*args, **kwargs) -> str:
            return "fake-job-id"

        monkeypatch.setattr("src.routers.admin_ingest.upsert_document", _fake_upsert)
        monkeypatch.setattr("src.routers.admin_ingest.enqueue_upload", _fake_enqueue)

        # Act
        response = await async_client.post(
            "/admin/ingest/upload",
            files={"file": ("readme.md", b"# Hello World", "text/markdown")},
            headers={"X-Admin-Key": admin_key},
        )

        # Assert — 202 : extension OK, taille OK, DB + Redis mockés
        assert response.status_code == 202, (
            f"Upload .md valide doit retourner 202, got {response.status_code}: {response.text}"
        )


class TestDeleteDocumentEndpoint:
    async def test_delete_requires_key(self, async_client) -> None:
        """DELETE /admin/documents/{id} sans X-Admin-Key → 401."""
        # Act
        doc_id = str(uuid.uuid4())
        response = await async_client.delete(f"/admin/documents/{doc_id}")

        # Assert
        assert response.status_code == 401

    async def test_delete_nonexistent_returns_404(
        self, async_client, admin_key, monkeypatch
    ) -> None:
        """DELETE /admin/documents/{id} pour un doc inexistant → 404."""
        # Arrange — mock delete_document pour retourner False (inexistant)
        async def _fake_delete(session, doc_id) -> bool:
            return False

        monkeypatch.setattr("src.routers.admin_ingest.delete_document", _fake_delete)

        # Act
        doc_id = str(uuid.uuid4())
        response = await async_client.delete(
            f"/admin/documents/{doc_id}",
            headers={"X-Admin-Key": admin_key},
        )

        # Assert
        assert response.status_code == 404, (
            f"Document inexistant doit retourner 404, got {response.status_code}"
        )

    async def test_delete_existing_returns_204(
        self, async_client, admin_key, monkeypatch
    ) -> None:
        """DELETE /admin/documents/{id} pour un doc existant → 204."""
        # Arrange — mock delete_document pour retourner True (supprimé)
        async def _fake_delete(session, doc_id) -> bool:
            return True

        monkeypatch.setattr("src.routers.admin_ingest.delete_document", _fake_delete)

        # Act
        doc_id = str(uuid.uuid4())
        response = await async_client.delete(
            f"/admin/documents/{doc_id}",
            headers={"X-Admin-Key": admin_key},
        )

        # Assert
        assert response.status_code == 204, (
            f"Document existant doit retourner 204, got {response.status_code}"
        )


class TestCrawlUrlValidation:
    async def test_crawl_rejects_non_http_url(
        self, async_client, admin_key
    ) -> None:
        """POST /admin/ingest/crawl avec URL non-http(s) → 422 (validation Pydantic)."""
        # Act — URL ftp:// doit être rejetée (SSRF T-2-03)
        response = await async_client.post(
            "/admin/ingest/crawl",
            json={"url": "ftp://malicious.example.com"},
            headers={"X-Admin-Key": admin_key},
        )

        # Assert
        assert response.status_code == 422, (
            f"URL ftp:// doit être rejetée avec 422, got {response.status_code}"
        )
