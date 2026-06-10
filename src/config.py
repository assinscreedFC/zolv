from pydantic import PostgresDsn, RedisDsn, SecretStr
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

    # Admin ingestion — requis, jamais loggé (T-2-01)
    ADMIN_API_KEY: SecretStr

    # Valeurs par défaut
    LITELLM_BASE_URL: str = "http://litellm:4000"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # BYO keys optionnelles
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None

    # Embeddings (Phase 2 — D-01/D-02)
    EMBED_MODEL: str = "bge-m3"
    EMBED_DIM: int = 1024

    # Rerank (Phase 3 — RAG-02, D-05/D-06)
    # Appel Infinity direct (pas via LiteLLM) — Pattern 5 RESEARCH.md
    RERANK_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANK_BASE_URL: str = "http://embeddings:7997"

    # Bornes crawl anti-DoS (D-04 / T-2-08)
    CRAWL_MAX_PAGES: int = 200
    CRAWL_MAX_DEPTH: int = 3

    # Upload temporaire (volume partagé api↔worker)
    UPLOAD_TMP_DIR: str = "/tmp/uploads"
    MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 Mo


# Singleton — échoue à l'import si une variable requise manque (fail-fast)
settings = Settings()
