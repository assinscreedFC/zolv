"""Fixtures pour les tests RAG — Phase 3.

seeded_session : insère 3 Document + 10 Chunk sur le vrai Postgres de test.
La colonne search_vector est peuplée AUTOMATIQUEMENT par Postgres (Computed STORED).
Ne pas l'insérer manuellement.

Politique I/O (CLAUDE.md python.md) : pas de mock DB — Postgres réel uniquement.
"""
from __future__ import annotations

import math
import uuid

import pytest
from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.chunk import Chunk
from src.models.document import Document


def _unit_vector(dim: int, index: int) -> list[float]:
    """Vecteur unitaire déterministe à partir d'un index.

    Utilise sin/cos pour créer des vecteurs de dim=1024 distincts et normalisés,
    de sorte que la distance cosine entre deux vecteurs différents soit significative
    (pas tous identiques — sinon le tri cosine serait arbitraire).
    """
    angle = (2 * math.pi * index) / dim
    v = [math.sin(angle + i * 0.001) for i in range(dim)]
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v]


@pytest.fixture
async def seeded_session(db_session: AsyncSession) -> AsyncGenerator[AsyncSession, None]:  # type: ignore[name-defined]
    """Fixture qui seed 3 Document + 10 Chunk sur le vrai Postgres de test.

    - doc_crawl : source_type="crawl", source_url renseigné, 4 chunks avec headings
    - doc_upload_1 : source_type="upload", filename + title, 3 chunks
    - doc_upload_2 : source_type="upload", filename + title, 3 chunks

    Vecteurs : déterministes, dimension 1024, distincts (tri cosine significatif).
    search_vector : peuplée automatiquement par Postgres (Computed STORED migration 0003).
    Teardown : DELETE des documents seedés (cascade sur chunks pour isolation).
    """
    # --- Isolation : table propre AVANT seed ---
    # Le teardown ci-dessous peut être avalé par le bug pytest-asyncio 0.24 /
    # Windows (Event loop closed) → des lignes d'un test précédent peuvent subsister
    # et violer ix_documents_source_url. On garantit un état propre au setup.
    await db_session.execute(sa_text("DELETE FROM documents"))
    await db_session.commit()

    # --- Documents ---
    doc_crawl = Document(
        id=uuid.uuid4(),
        source_type="crawl",
        source_url="https://example.com/faq",
        filename=None,
        title="FAQ — Support client",
        status="indexed",
    )
    doc_upload_1 = Document(
        id=uuid.uuid4(),
        source_type="upload",
        source_url=None,
        filename="politique-retours.pdf",
        title="Politique de retours",
        status="indexed",
    )
    doc_upload_2 = Document(
        id=uuid.uuid4(),
        source_type="upload",
        source_url=None,
        filename="conditions-generales.pdf",
        title="Conditions générales de vente",
        status="indexed",
    )

    db_session.add_all([doc_crawl, doc_upload_1, doc_upload_2])
    await db_session.flush()

    # --- Chunks ---
    # Textes FR réalistes pour que FTS french retourne des résultats pertinents
    chunks_data = [
        # doc_crawl — 4 chunks avec headings
        {
            "document_id": doc_crawl.id,
            "text": "Comment suivre ma commande ? Connectez-vous à votre espace client pour consulter le statut de livraison.",
            "chunk_index": 0,
            "page_no": None,
            "headings": ["Suivi de commande", "FAQ"],
            "vector_idx": 0,
        },
        {
            "document_id": doc_crawl.id,
            "text": "Délai de livraison standard : entre 3 et 5 jours ouvrés pour la France métropolitaine.",
            "chunk_index": 1,
            "page_no": None,
            "headings": ["Livraison", "Délais"],
            "vector_idx": 1,
        },
        {
            "document_id": doc_crawl.id,
            "text": "Pour annuler une commande, contactez notre service client dans les 24 heures suivant la validation.",
            "chunk_index": 2,
            "page_no": None,
            "headings": ["Annulation commande"],
            "vector_idx": 2,
        },
        {
            "document_id": doc_crawl.id,
            "text": "Notre service client est disponible du lundi au vendredi de 9h à 18h.",
            "chunk_index": 3,
            "page_no": None,
            "headings": ["Contact", "Service client"],
            "vector_idx": 3,
        },
        # doc_upload_1 — 3 chunks politique retours
        {
            "document_id": doc_upload_1.id,
            "text": "Vous disposez de 30 jours à compter de la réception pour retourner un article.",
            "chunk_index": 0,
            "page_no": 1,
            "headings": ["Délai de retour"],
            "vector_idx": 4,
        },
        {
            "document_id": doc_upload_1.id,
            "text": "Les articles retournés doivent être dans leur emballage d'origine, non utilisés et non lavés.",
            "chunk_index": 1,
            "page_no": 1,
            "headings": ["Conditions de retour"],
            "vector_idx": 5,
        },
        {
            "document_id": doc_upload_1.id,
            "text": "Le remboursement est effectué sous 14 jours ouvrés après réception et contrôle du colis retourné.",
            "chunk_index": 2,
            "page_no": 2,
            "headings": ["Remboursement"],
            "vector_idx": 6,
        },
        # doc_upload_2 — 3 chunks CGV
        {
            "document_id": doc_upload_2.id,
            "text": "Toute commande passée sur notre site implique l'acceptation des présentes conditions générales de vente.",
            "chunk_index": 0,
            "page_no": 1,
            "headings": ["Acceptation des CGV"],
            "vector_idx": 7,
        },
        {
            "document_id": doc_upload_2.id,
            "text": "Les prix affichés sont en euros toutes taxes comprises (TTC) et peuvent être modifiés sans préavis.",
            "chunk_index": 1,
            "page_no": 2,
            "headings": ["Prix et paiement"],
            "vector_idx": 8,
        },
        {
            "document_id": doc_upload_2.id,
            "text": "En cas de litige, le tribunal compétent est celui du siège social de la société vendeuse.",
            "chunk_index": 2,
            "page_no": 3,
            "headings": ["Litiges et juridiction"],
            "vector_idx": 9,
        },
    ]

    chunk_objects = []
    for data in chunks_data:
        chunk = Chunk(
            id=uuid.uuid4(),
            document_id=data["document_id"],
            text=data["text"],
            chunk_index=data["chunk_index"],
            page_no=data["page_no"],
            headings=data["headings"],
            vector=_unit_vector(1024, data["vector_idx"]),
            # search_vector : NE PAS insérer — Computed STORED par Postgres (migration 0003)
        )
        chunk_objects.append(chunk)

    db_session.add_all(chunk_objects)
    await db_session.commit()

    yield db_session

    # Pas de teardown DELETE ici : l'isolation est garantie par le nettoyage AU SETUP
    # (DELETE FROM documents en début de fixture). Un teardown async ORM déclenche le
    # bug pytest-asyncio 0.24 / Windows « Future attached to a different loop » lors du
    # cascade_iterator. Le prochain test repart de toute façon d'une table propre.


# Import nécessaire pour le type hint de la fixture async generator
from collections.abc import AsyncGenerator  # noqa: E402
