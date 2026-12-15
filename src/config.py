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
    # Désactivable pour un déploiement léger 1-modèle (Infinity ne sert que bge-m3) :
    # le pipeline retombe alors sur l'ordre RRF (dégradé mais fonctionnel).
    RERANK_ENABLED: bool = True

    # Bornes crawl anti-DoS (D-04 / T-2-08)
    CRAWL_MAX_PAGES: int = 200
    CRAWL_MAX_DEPTH: int = 3

    # Upload temporaire (volume partagé api↔worker)
    UPLOAD_TMP_DIR: str = "/tmp/uploads"
    MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 Mo

    # Agent (Phase 4 — AGENT-01/03, GA2/GA4)
    CONFIDENCE_THRESHOLD: float = 0.85          # AGENT-03 — seuil auto-send (figé ROADMAP)
    RELEVANCE_FLOOR: float = 0.30               # GUARD-01 — floor sigmoid sur top passage
    CLASSIFY_MODEL: str = "openai/zolv-chat"    # GA2 — alias LiteLLM cheap classification
    DRAFT_MODEL: str = "openai/zolv-chat"       # GA4 — alias LiteLLM rédaction

    # Éval CI (Phase 8 — OBS-03)
    LLM_JUDGE_MODEL: str = "openai/zolv-chat"    # alias LiteLLM juge DeepEval gate CI
    LLM_JUDGE_SAMPLE_RATE: float = 0.08           # taux d'échantillonnage juge live (OBS-04)

    # Canal widget + handoff (Phase 5 — CHAN/HAND)
    CHAT_CORS_ORIGINS: list[str] = ["*"]        # override en prod : liste d'origines explicites (T-05-09)
    CHAT_RATE_LIMIT: str = "20/minute"          # slowapi format — par IP (T-05-01)
    CHAT_RATE_LIMIT_CONV: str = "10/minute"     # par conversation_id (T-05-08)
    WIDGET_STATIC_DIR: str = "frontend/widget/dist"
    INBOX_STATIC_DIR: str = "frontend/inbox/dist"

    # Shopify Connector (Phase 11 — SHOP-01..04). Intégration optionnelle :
    # le connecteur est désactivé (fetch_order_facts retourne None) si domain ou token est None.
    SHOPIFY_SHOP_DOMAIN: str | None = None        # ex. "mystore.myshopify.com"
    SHOPIFY_ADMIN_TOKEN: SecretStr | None = None  # X-Shopify-Access-Token, scope read_orders, jamais loggé
    SHOPIFY_API_VERSION: str = "2026-04"          # version stable Admin GraphQL courante
    SHOPIFY_RETURN_WINDOW_DAYS: int = 30          # fenêtre de retour configurable (SHOP-02)
    SHOPIFY_TIMEOUT: float = 5.0                  # timeout secondes hot-path (SHOP-04)

    # Learning Loop (Phase 12 — LEARN-01..04)
    LEARN_GATE_THRESHOLD: float = 0.85       # faithfulness gate pour corrections (LEARN-02)
    LEARN_EWMA_ALPHA: float = 0.1            # lissage EWMA (LEARN-03, verrouillé ROADMAP)
    LEARN_EWMA_WINDOW_DAYS: int = 30         # fenêtre de lookback EWMA
    LEARN_THRESHOLD_MIN: float = 0.70        # borne inférieure clamp seuil auto-send
    LEARN_THRESHOLD_MAX: float = 0.95        # borne supérieure clamp seuil auto-send
    LEARN_THRESHOLD_OFFSET: float = 0.05     # offset EWMA→seuil (RESEARCH A1)


# Singleton — échoue à l'import si une variable requise manque (fail-fast)
settings = Settings()
