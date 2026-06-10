import os
import pytest
from collections.abc import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession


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


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Session DB async pour tests d'intégration (nécessite Postgres de test).

    Tests qui utilisent cette fixture doivent être marqués @pytest.mark.integration.
    Rollback automatique en teardown pour isoler les tests.
    Si la DB est indisponible, le test échoue proprement (connexion refusée),
    pas la collecte pytest.
    """
    from src.db import async_session_factory

    session: AsyncSession = async_session_factory()
    try:
        yield session
    finally:
        await session.rollback()
        await session.close()


@pytest.fixture
def fake_embed():
    """Fonction async qui retourne des vecteurs zéro de dim 1024.

    Utilisable pour monkeypatcher src.ingestion.embedder.embed_texts
    dans les tests unitaires et d'intégration.
    """

    async def _fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.0] * 1024 for _ in texts]

    return _fake_embed
