from arq.connections import RedisSettings

from src.config import settings


async def ping(ctx: dict) -> str:
    """Tâche noop de santé — garantit qu'Arq a au moins une fonction enregistrée."""
    return "pong"


class WorkerSettings:
    """Stub Arq WorkerSettings — lancé via `arq src.worker.WorkerSettings`."""

    functions = [ping]
    redis_settings = RedisSettings.from_dsn(str(settings.REDIS_URL))
