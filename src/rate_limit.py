"""Module rate-limit partagé — limiter slowapi pour l'endpoint public /chat.

Centralisé ici pour permettre l'import depuis chat.py ET main.py sans
import circulaire (Pattern 3 RESEARCH — T-05-01).
"""
from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config import settings

# Limiter par IP — storage Redis pour distribution multi-worker (T-05-01)
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=str(settings.REDIS_URL),
)
