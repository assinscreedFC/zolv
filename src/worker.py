from arq.connections import RedisSettings

from src.config import settings


class WorkerSettings:
    """Stub Arq WorkerSettings — lancé via `arq src.worker.WorkerSettings`."""

    functions: list = []
    redis_settings = RedisSettings.from_dsn(str(settings.REDIS_URL))
