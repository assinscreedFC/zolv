"""Dépendance d'authentification admin — X-Admin-Key timing-safe (D-13, T-2-01).

Ne jamais logger la clé admin. Comparaison timing-safe via secrets.compare_digest.
"""
import secrets

from fastapi import HTTPException, Security
from fastapi.security.api_key import APIKeyHeader

from src.config import settings

_api_key_header = APIKeyHeader(name="X-Admin-Key", auto_error=False)


async def require_admin_key(key: str | None = Security(_api_key_header)) -> None:
    """Vérifie que X-Admin-Key est valide. Lève HTTPException(401) sinon.

    Timing-safe : secrets.compare_digest évite les attaques par timing side-channel.
    La clé n'est jamais loggée (T-2-09).
    """
    expected = settings.ADMIN_API_KEY.get_secret_value()
    if not key or not secrets.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="Invalid admin key")
