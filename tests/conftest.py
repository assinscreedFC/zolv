import asyncio
import os
import sys
import pytest
from collections.abc import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool


# Sur Windows, ProactorEventLoop ferme la loop avant les teardowns session-scope
# dans pytest-asyncio 0.24 (bug). SelectorEventLoop évite ce problème.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


# Override env vars de test AVANT tout import de src.config
# pour éviter que le singleton Settings() plante hors Docker
def pytest_configure(config):
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test",
    )
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
    os.environ.setdefault("LITELLM_MASTER_KEY", "sk-test-master-key")
    os.environ.setdefault("ADMIN_API_KEY", "test-admin-key-0123456789")


# pytest_httpx: ne pas exiger que toutes les réponses mockées soient consommées.
# Nécessaire pour les tests qui enregistrent plus de mocks que max_pages ne
# permettra d'en consommer (ex: test_max_pages_respected).
@pytest.fixture
def assert_all_responses_were_requested() -> bool:
    return False


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    from src.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


@pytest.fixture
def admin_key() -> str:
    """Clé admin de test factice — jamais utilisée en production."""
    return "test-admin-key-0123456789"


@pytest.fixture(scope="session")
def db_engine():
    """Engine SQLAlchemy partagé pour toute la session de tests.

    Fixture synchrone (non-async) pour éviter les problèmes de teardown
    cross-loop dans pytest-asyncio 0.24 sur Windows (ProactorEventLoop).
    NullPool : pas de connexion persistée, dispose() est no-op.
    """
    from src.config import settings

    engine = create_async_engine(
        str(settings.DATABASE_URL),
        poolclass=NullPool,
    )
    yield engine
    # NullPool — dispose() synchrone suffit, pas d'await nécessaire


@pytest.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Session DB async pour tests d'intégration (nécessite Postgres de test).

    Engine synchrone (session-scope) + session async (function-scope).
    NullPool : pas de pool à libérer, close() est best-effort.
    Workaround pytest-asyncio 0.24 + Windows/Python 3.13 (Future cross-loop).
    """
    session_factory = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )
    session: AsyncSession = session_factory()
    try:
        yield session
    finally:
        # Best-effort close — NullPool ne réutilise pas les connexions donc
        # les erreurs de teardown cross-loop (pytest-asyncio 0.24 Windows bug)
        # sont non-bloquantes et n'affectent pas la validité des tests.
        try:
            await session.close()
        except Exception:
            pass


@pytest.fixture
def fake_embed():
    """Fonction async qui retourne des vecteurs zéro de dim 1024.

    Utilisable pour monkeypatcher src.ingestion.embedder.embed_texts
    dans les tests unitaires et d'intégration.
    """

    async def _fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.0] * 1024 for _ in texts]

    return _fake_embed
