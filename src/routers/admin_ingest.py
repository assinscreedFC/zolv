"""Router admin d'ingestion — endpoints crawl/upload/list/delete (D-12).

Protégés par X-Admin-Key timing-safe (D-13, T-2-01).
Validation upload : extension {.pdf,.docx,.md} + taille MAX_UPLOAD_BYTES (T-2-11).
Filename sanitisé côté serveur — path traversal mitigé (T-2-17).
"""
import hashlib
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Optional

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.db import async_session_factory
from src.repos.document_repo import (
    delete_document,
    list_documents,
    upsert_document,
)
from src.routers.admin_auth import require_admin_key

logger = logging.getLogger(__name__)

# Extensions upload autorisées (T-2-11)
_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".md"}

router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(require_admin_key)],
)


# ---------------------------------------------------------------------------
# Helpers publics — définis au niveau module pour être patchables dans les tests
# ---------------------------------------------------------------------------


async def enqueue_crawl(document_id: str, url: str) -> str:
    """Enqueue un job Arq ingest_crawl_job. Patchable dans les tests."""
    pool = await create_pool(RedisSettings.from_dsn(str(settings.REDIS_URL)))
    try:
        job = await pool.enqueue_job("ingest_crawl_job", document_id, url)
        return job.job_id if job else "no-job"
    finally:
        await pool.aclose()


async def enqueue_upload(document_id: str, tmp_path: str, filename: str) -> str:
    """Enqueue un job Arq ingest_upload_job. Patchable dans les tests."""
    pool = await create_pool(RedisSettings.from_dsn(str(settings.REDIS_URL)))
    try:
        job = await pool.enqueue_job("ingest_upload_job", document_id, tmp_path, filename)
        return job.job_id if job else "no-job"
    finally:
        await pool.aclose()


# ---------------------------------------------------------------------------
# Dépendance session DB
# ---------------------------------------------------------------------------


async def get_session():
    """Fournit une session DB scoped à la requête — commit ou rollback en sortie."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ---------------------------------------------------------------------------
# Schémas Pydantic
# ---------------------------------------------------------------------------


class CrawlRequest(BaseModel):
    url: str
    max_pages: Optional[int] = None
    max_depth: Optional[int] = None

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, v: str) -> str:
        """Valider que l'URL est http ou https (SSRF mitigation T-2-03)."""
        if not v.startswith(("http://", "https://")):
            raise ValueError("URL doit commencer par http:// ou https://")
        return v


class DocumentResponse(BaseModel):
    id: uuid.UUID
    source_type: str
    source_url: Optional[str] = None
    filename: Optional[str] = None
    title: Optional[str] = None
    status: str
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/ingest/crawl", status_code=202)
async def crawl_ingest(
    body: CrawlRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Enqueue un job de crawl pour l'URL donnée (INGEST-01).

    Retourne immédiatement un document_id. Le pipeline tourne en arrière-plan.
    enqueue_crawl est appelé via sys.modules pour permettre le monkeypatch dans les tests.
    """
    _mod = sys.modules[__name__]
    doc = await upsert_document(
        session,
        {
            "source_type": "crawl",
            "source_url": body.url,
            "status": "pending",
        },
    )
    document_id = str(doc.id)
    await _mod.enqueue_crawl(document_id, body.url)
    logger.info("crawl enqueued — document_id=%s url=%s", document_id, body.url)
    return {"document_id": document_id}


@router.post("/ingest/upload", status_code=202)
async def upload_ingest(
    file: UploadFile,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Upload et ingestion d'un fichier PDF/DOCX/MD (INGEST-02, T-2-11, T-2-17).

    Validation : extension whitelist + taille MAX_UPLOAD_BYTES.
    Filename sanitisé côté serveur (path traversal mitigé).
    """
    # Validation extension (T-2-11)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Extension non autorisée. Autorisées : {sorted(_ALLOWED_EXTENSIONS)}",
        )

    # Lecture bornée — détection dépassement taille (T-2-11)
    max_bytes = settings.MAX_UPLOAD_BYTES
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Fichier trop volumineux (max {max_bytes // (1024 * 1024)} Mo)",
        )

    # Hash SHA-256 pour déduplication (D-10)
    content_hash = hashlib.sha256(content).hexdigest()

    # Nom sécurisé côté serveur — pas de path traversal (T-2-17)
    safe_filename = Path(file.filename or "upload").name  # os.path.basename
    unique_name = f"{uuid.uuid4().hex}{suffix}"

    # Créer le dossier tmp si absent
    tmp_dir = settings.UPLOAD_TMP_DIR
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, unique_name)

    # Upsert avant écriture — skip si hash inchangé
    doc = await upsert_document(
        session,
        {
            "source_type": "upload",
            "filename": safe_filename,
            "content_hash": content_hash,
            "status": "pending",
        },
    )
    document_id = str(doc.id)

    # Skip si document déjà indexé avec le même hash
    if doc.status == "indexed":
        logger.info("upload skip — hash inchangé filename=%s", safe_filename)
        return JSONResponse(
            status_code=200,
            content={"document_id": document_id, "skipped": True},
        )

    # Écrire le fichier tmp
    with open(tmp_path, "wb") as f:
        f.write(content)

    _mod = sys.modules[__name__]
    await _mod.enqueue_upload(document_id, tmp_path, safe_filename)
    logger.info("upload enqueued — document_id=%s filename=%s", document_id, safe_filename)
    return {"document_id": document_id, "skipped": False}


@router.get("/documents", response_model=list[DocumentResponse])
async def list_docs(
    session: AsyncSession = Depends(get_session),
) -> list[DocumentResponse]:
    """Liste tous les documents avec leur statut (ROADMAP success criteria 4, T-2-16)."""
    docs = await list_documents(session)
    return [DocumentResponse.model_validate(doc) for doc in docs]


@router.delete("/documents/{document_id}", status_code=204)
async def delete_doc(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> None:
    """Supprime un document (et ses chunks en cascade). 404 si inexistant (D-11)."""
    deleted = await delete_document(session, document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document introuvable")
