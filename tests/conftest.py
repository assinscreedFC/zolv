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


@pytest.fixture(autouse=True)
def override_limiter_memory():
    """Remplace le limiter slowapi Redis par un limiter in-memory pour les tests.

    Redis n'est pas disponible en dehors de Docker Compose — le limiter Redis
    ferait échouer tous les tests de /chat avec ConnectionRefusedError.
    On substitue un limiter memory:// uniquement pour la durée du test.

    Patche également async_session_factory dans chat.py avec un factory NullPool
    pour éviter le bug Windows pytest-asyncio 0.24 (cross-loop pool cleanup).
    """
    from slowapi import Limiter
    from slowapi.util import get_remote_address
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    import src.rate_limit as rate_limit_mod

    original_limiter = rate_limit_mod.limiter
    memory_limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")
    rate_limit_mod.limiter = memory_limiter

    # Patch aussi le module chat si déjà importé
    try:
        import src.routers.chat as chat_mod
        chat_mod.limiter = memory_limiter
    except ImportError:
        pass

    # Patch app.state si l'app est déjà construite
    try:
        from src.main import app
        app.state.limiter = memory_limiter
    except Exception:
        pass

    # Patch async_session_factory dans chat.py + admin_inbox.py avec NullPool pour éviter
    # le bug Windows pytest-asyncio (event loop fermée avant cleanup du pool)
    from src.config import settings

    _null_engine = create_async_engine(str(settings.DATABASE_URL), poolclass=NullPool)
    _null_factory = async_sessionmaker(
        _null_engine, class_=AsyncSession, expire_on_commit=False
    )

    original_factory_chat = None
    try:
        import src.routers.chat as chat_mod
        original_factory_chat = chat_mod.async_session_factory
        chat_mod.async_session_factory = _null_factory
    except Exception:
        pass

    original_factory_inbox = None
    try:
        import src.routers.admin_inbox as inbox_mod
        original_factory_inbox = inbox_mod.async_session_factory
        inbox_mod.async_session_factory = _null_factory
    except Exception:
        pass

    original_factory_dash = None
    try:
        import src.routers.admin_dashboard as dash_mod
        original_factory_dash = dash_mod.async_session_factory
        dash_mod.async_session_factory = _null_factory
    except Exception:
        pass

    original_factory_channels = None
    try:
        import src.routers.channels as channels_mod
        original_factory_channels = channels_mod.async_session_factory
        channels_mod.async_session_factory = _null_factory
    except Exception:
        pass

    yield

    rate_limit_mod.limiter = original_limiter
    if original_factory_chat is not None:
        try:
            chat_mod.async_session_factory = original_factory_chat
        except Exception:
            pass
    if original_factory_inbox is not None:
        try:
            inbox_mod.async_session_factory = original_factory_inbox
        except Exception:
            pass
    if original_factory_dash is not None:
        try:
            dash_mod.async_session_factory = original_factory_dash
        except Exception:
            pass
    if original_factory_channels is not None:
        try:
            channels_mod.async_session_factory = original_factory_channels
        except Exception:
            pass


@pytest.fixture(autouse=True)
def noop_channels_run_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remplace run_agent dans channels.py par un no-op async (Plan 09-01).

    Le checkpointer LangGraph n'est pas initialisé hors Docker — sans ce patch,
    tous les tests de canal qui passent verify_request lèvent RuntimeError
    "Checkpointer not initialized". On patche uniquement la référence importée
    dans src.routers.channels (pas src.agent.runner) pour ne pas casser les
    tests dédiés de l'agent qui appellent runner directement.
    """
    async def _noop_run_agent(message: str, conversation_id, session) -> dict:
        return {"draft": "noop-draft", "citations": []}

    try:
        import src.routers.channels as channels_mod
        monkeypatch.setattr(channels_mod, "run_agent", _noop_run_agent)
    except ImportError:
        pass


@pytest.fixture(autouse=True)
def noop_maybe_enqueue_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remplace maybe_enqueue_judge dans chat.py par un no-op async (OBS-04, déterminisme).

    Le sampler a ~8% de chances de tenter un enqueue Redis lors des tests /chat.
    Redis n'est pas disponible hors Docker — on court-circuite la référence importée
    dans src.routers.chat uniquement (pas dans src.eval.llm_judge) pour garantir le
    déterminisme des tests /chat sans casser les tests dédiés du sampler qui appellent
    directement maybe_enqueue_judge depuis src.eval.llm_judge.
    """
    async def _noop(*args, **kwargs) -> None:
        return None

    # Patch uniquement la référence importée dans chat.py — pas le module source
    # (les tests test_llm_judge_sampler.py utilisent la référence directe dans llm_judge)
    try:
        import src.routers.chat as chat_mod
        monkeypatch.setattr(chat_mod, "maybe_enqueue_judge", _noop)
    except ImportError:
        pass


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
