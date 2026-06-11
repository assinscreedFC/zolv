"""Fixtures partagées pour les tests du module agent (Phase 4).

Mirrors style de tests/conftest.py et tests/rag/conftest.py.

- mock_passages : liste de passages factices avec id composé {document_id}:{chunk_index}
  (format exact produit par retrieve_node en 04-02) — champ `score` (logit brut).
- seeded_conversation : insère une Conversation en DB et yield son id.
- agent_checkpointer : fixture async qui initialise un AsyncPostgresSaver sur pool psycopg.
- litellm_use_httpx : autouse fixture forçant LiteLLM à utiliser httpx (pytest-httpx compat).
"""
from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator

import litellm
import pytest
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from src.config import settings
from src.models.conversation import Conversation


@pytest.fixture(autouse=True, scope="session")
def litellm_use_httpx() -> None:
    """Force LiteLLM à utiliser httpx pour les appels async.

    [Rule 1 - Bug] LiteLLM 1.88.1 utilise aiohttp par défaut pour les requêtes async,
    ce qui contourne pytest-httpx (qui ne patche que httpx.AsyncHTTPTransport).
    Ce flag force le client httpx, permettant l'interception par HTTPXMock.
    """
    litellm.disable_aiohttp_transport = True


@pytest.fixture
def mock_passages() -> list[dict]:
    """Passages factices pour les tests guardrail/decide/runner.

    Le champ `id` est au format composé `{document_id}:{chunk_index}` —
    exactement comme le construit retrieve_node (04-02 Task 2).
    Le champ `score` porte le logit brut du cross-encoder (pas sigmoid).
    Exemples : 2.5 → sigmoid ≈ 0.924, 1.0 → sigmoid ≈ 0.731, -3.0 → sigmoid ≈ 0.047.
    """
    doc_id_1 = "11111111-1111-1111-1111-111111111111"
    doc_id_2 = "22222222-2222-2222-2222-222222222222"
    return [
        {
            "id": f"{doc_id_1}:0",
            "text": "Notre politique de retour est de 30 jours à compter de la réception.",
            "score": 2.5,
            "document_id": doc_id_1,
            "title": "Politique de retours",
            "source_url": "https://example.com/retours",
            "filename": None,
            "page_no": 1,
            "headings": ["Délai de retour"],
            "chunk_index": 0,
        },
        {
            "id": f"{doc_id_1}:1",
            "text": "Vous pouvez retourner tout article non utilisé dans son emballage d'origine.",
            "score": 1.0,
            "document_id": doc_id_1,
            "title": "Politique de retours",
            "source_url": "https://example.com/retours",
            "filename": None,
            "page_no": 1,
            "headings": ["Conditions"],
            "chunk_index": 1,
        },
        {
            "id": f"{doc_id_2}:0",
            "text": "La livraison standard prend entre 3 et 5 jours ouvrés.",
            "score": -3.0,
            "document_id": doc_id_2,
            "title": "FAQ Livraison",
            "source_url": None,
            "filename": "faq.pdf",
            "page_no": 2,
            "headings": ["Délais"],
            "chunk_index": 0,
        },
    ]


@pytest.fixture
def seeded_conversation() -> uuid.UUID:
    """Insère une Conversation en DB et retourne son id.

    Utile pour tester test_escalade (AGENT-03) et test_checkpoint (AGENT-04).

    [Rule 1 - Bug] Fixture synchrone qui gère sa propre boucle asyncio.
    Évite les problèmes de cross-loop asyncpg quand un test async utilise db_session
    après que seeded_conversation a fait du travail async sur la boucle session.
    db_session du test reste vierge (sans connexion asyncpg préouverte).
    """
    import asyncio as _asyncio
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(str(settings.DATABASE_URL), poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _seed() -> uuid.UUID:
        async with session_factory() as session:
            conv = Conversation(status="open", channel="admin")
            session.add(conv)
            await session.commit()
            await session.refresh(conv)
            return conv.id

    loop = _asyncio.new_event_loop()
    try:
        conv_id = loop.run_until_complete(_seed())
    finally:
        loop.run_until_complete(engine.dispose())
        loop.close()

    return conv_id


@pytest.fixture
async def agent_checkpointer() -> AsyncGenerator[AsyncPostgresSaver, None]:
    """Initialise un AsyncPostgresSaver sur pool psycopg dédié pour tests.

    Pattern Code Examples RESEARCH (test_checkpoint).
    URL convertie postgresql+asyncpg → postgresql (Pitfall 1).
    """
    db_url = str(settings.DATABASE_URL).replace("postgresql+asyncpg://", "postgresql://")
    pool = AsyncConnectionPool(
        conninfo=db_url,
        min_size=1,
        max_size=2,
        kwargs={"autocommit": True},
        open=False,
    )
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()
    yield checkpointer
    await pool.close()
