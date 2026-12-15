"""Tests pydantic-settings fail-fast (D-06, T-01-02, T-01-03)."""
import os
import pytest
from pydantic import ValidationError


def test_settings_loads_from_env(monkeypatch):
    """Avec les vars d'env requises, Settings s'instancie et LITELLM_BASE_URL a sa valeur par défaut."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://zolv:pass@localhost:5432/zolv")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-master")
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")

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
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://custom-litellm:9000")

    from src.config import Settings
    s = Settings(_env_file=None)

    assert s.LITELLM_BASE_URL == "http://custom-litellm:9000"


def test_admin_api_key_required(monkeypatch):
    """Sans ADMIN_API_KEY, Settings lève ValidationError au démarrage (fail-fast, T-2-01)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://zolv:pass@localhost:5432/zolv")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-master")
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)

    from src.config import Settings
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_admin_api_key_is_secret_str(monkeypatch):
    """ADMIN_API_KEY est un SecretStr — sa valeur n'est pas exposée via repr (T-2-01)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://zolv:pass@localhost:5432/zolv")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-master")
    monkeypatch.setenv("ADMIN_API_KEY", "super-secret-key")

    from src.config import Settings
    s = Settings(_env_file=None)

    # SecretStr masque la valeur dans repr/str
    assert "super-secret-key" not in repr(s.ADMIN_API_KEY)
    assert s.ADMIN_API_KEY.get_secret_value() == "super-secret-key"


def test_crawl_defaults(monkeypatch):
    """CRAWL_MAX_PAGES et CRAWL_MAX_DEPTH ont des valeurs par défaut conservatrices (T-2-08)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://zolv:pass@localhost:5432/zolv")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-master")
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")

    from src.config import Settings
    s = Settings(_env_file=None)

    assert s.CRAWL_MAX_PAGES == 200
    assert s.CRAWL_MAX_DEPTH == 3
    assert s.MAX_UPLOAD_BYTES == 50 * 1024 * 1024


@pytest.mark.parametrize("field", ["CLASSIFY_MODEL", "DRAFT_MODEL", "LLM_JUDGE_MODEL"])
def test_default_llm_models_are_routed_through_litellm_proxy(field: str) -> None:
    """Sans préfixe de fournisseur, le SDK LiteLLM refuse un alias du proxy
    ("LLM Provider NOT provided") et classify retombe toujours sur 'other'."""
    from src.config import Settings

    default = Settings.model_fields[field].default

    assert default.startswith("openai/"), f"{field}={default!r} doit être 'openai/<alias du proxy>'"
