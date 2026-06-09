import os
import pytest
from httpx import AsyncClient, ASGITransport


# Override env vars de test AVANT tout import de src.config
# pour éviter que le singleton Settings() plante hors Docker
def pytest_configure(config):
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test",
    )
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
    os.environ.setdefault("LITELLM_MASTER_KEY", "sk-test-master-key")


@pytest.fixture
async def async_client():
    from src.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client
