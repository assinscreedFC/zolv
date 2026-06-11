"""Checkpointer LangGraph — pool psycopg dédié pour AsyncPostgresSaver (AGENT-04).

Pool séparé du pool SQLAlchemy/asyncpg : AsyncPostgresSaver requiert psycopg 3,
incompatible avec asyncpg. Les deux coexistent sans conflit sur la même DB.

L'URL est convertie de postgresql+asyncpg:// vers postgresql:// (Pitfall 1).
setup() crée les tables checkpoint_* idempotentiellement (Pitfall 3).
Ne jamais passer pipeline=True avec un pool (Pitfall 5).

Références : Pattern 2 RESEARCH.md, langgraph-checkpoint-postgres PyPI, psycopg docs.
"""
from __future__ import annotations

from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from src.config import settings

# Singletons module-level — initialisés dans le lifespan FastAPI
_checkpoint_pool: AsyncConnectionPool | None = None
_checkpointer: AsyncPostgresSaver | None = None


async def init_checkpointer() -> None:
    """Initialise le pool psycopg dédié et le checkpointer AsyncPostgresSaver.

    Appeler une seule fois dans le lifespan FastAPI au démarrage.
    Crée les tables checkpoint_* si elles n'existent pas (idempotent).
    L'URL DATABASE_URL n'est jamais loggée (T-04-01 — contient le mot de passe).
    """
    global _checkpoint_pool, _checkpointer
    # Conversion URL asyncpg → psycopg (Pitfall 1) — T-04-01 : pas de log du conninfo
    db_url = str(settings.DATABASE_URL).replace("postgresql+asyncpg://", "postgresql://")
    _checkpoint_pool = AsyncConnectionPool(
        conninfo=db_url,
        max_size=5,                         # pool modeste — pas très concurrent en v0 (T-04-03)
        kwargs={"autocommit": True},        # REQUIS par AsyncPostgresSaver
        open=False,
    )
    await _checkpoint_pool.open()
    _checkpointer = AsyncPostgresSaver(_checkpoint_pool)
    # Crée les tables checkpoint_* si elles n'existent pas — idempotent (Pitfall 3)
    await _checkpointer.setup()


async def get_checkpointer() -> AsyncPostgresSaver:
    """Retourne le checkpointer singleton.

    Raises:
        RuntimeError: si init_checkpointer() n'a pas été appelé au préalable.
    """
    global _checkpointer
    if _checkpointer is None:
        raise RuntimeError(
            "Checkpointer not initialized — call init_checkpointer() at startup"
        )
    return _checkpointer


async def close_checkpointer() -> None:
    """Ferme le pool psycopg. Appeler dans le teardown du lifespan FastAPI."""
    global _checkpoint_pool, _checkpointer
    if _checkpoint_pool is not None:
        await _checkpoint_pool.close()
    _checkpoint_pool = None
    _checkpointer = None
