from pydantic import PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Requis — absence = ValidationError au démarrage (fail-fast) — T-01-02, T-01-03
    DATABASE_URL: PostgresDsn
    REDIS_URL: RedisDsn
    LITELLM_MASTER_KEY: str

    # Valeurs par défaut
    LITELLM_BASE_URL: str = "http://litellm:4000"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # BYO keys optionnelles
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None


# Singleton — échoue à l'import si une variable requise manque (fail-fast)
settings = Settings()
