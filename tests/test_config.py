"""Tests pydantic-settings fail-fast (D-06, T-01-02, T-01-03)."""
import os
import pytest
from pydantic import ValidationError


def test_settings_loads_from_env(monkeypatch):
    """Avec les vars d'env requises, Settings s'instancie et LITELLM_BASE_URL a sa valeur par défaut."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://zolv:pass@localhost:5432/zolv")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-master")

    from src.config import Settings
    s = Settings(_env_file=None)

    assert s.LITELLM_BASE_URL == "http://litellm:4000"
    assert str(s.DATABASE_URL).startswith("postgresql+asyncpg://")
    assert str(s.REDIS_URL).startswith("redis://")


def test_missing_required_raises(monkeypatch):
    """Sans DATABASE_URL, Settings lève ValidationError au démarrage (fail-fast)."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)

    from src.config import Settings
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_litellm_url(monkeypatch):
    """LITELLM_BASE_URL est lu depuis l'env si défini."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://zolv:pass@localhost:5432/zolv")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-master")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://custom-litellm:9000")

    from src.config import Settings
    s = Settings(_env_file=None)

    assert s.LITELLM_BASE_URL == "http://custom-litellm:9000"
