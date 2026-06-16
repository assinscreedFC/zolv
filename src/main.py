import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from src.agent.checkpointer import close_checkpointer, init_checkpointer
from src.channels import registry as channel_registry
from src.observability import setup_tracing, shutdown_tracing
from src.config import settings
from src.rate_limit import limiter
from src.routers import admin_agent, admin_dashboard, admin_inbox, admin_ingest, chat, health
from src.routers import channels as channels_router
from src.routers import search as admin_search

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan FastAPI — initialise et ferme le checkpointer psycopg (AGENT-04)."""
    await init_checkpointer()
    channel_registry.register_defaults()  # CHAN-04/CHAN-05/CHAN-07/CHAN-09 — widget+email+telegram
    app.state.otel_provider = setup_tracing()  # OBS-01 — spans par nœud + callback LiteLLM

    # CHAN-09 — Telegram setWebhook (guarded by env presence — T-09-14, T-09-15)
    # Guard ensures email-only and test deployments boot without Telegram config.
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    tg_url = os.environ.get("TELEGRAM_WEBHOOK_URL")
    tg_secret = os.environ.get("CHANNEL_TELEGRAM_SECRET")
    if tg_token and tg_url:
        from aiogram import Bot

        _tg_bot = Bot(token=tg_token)
        try:
            await _tg_bot.set_webhook(url=tg_url, secret_token=tg_secret)
        except Exception:
            # Transient Telegram API error must not crash startup (T-09-15).
            # Token/secret never logged (T-09-14).
            logger.warning("Telegram setWebhook failed — bot will not receive updates until resolved")
        finally:
            await _tg_bot.session.close()

    yield
    shutdown_tracing(getattr(app.state, "otel_provider", None))
    await close_checkpointer()


def create_app() -> FastAPI:
    app = FastAPI(title="Zolv", version="0.1.0", lifespan=lifespan)

    # Rate-limit slowapi — state + handler 429 (T-05-01)
    # Doit être configuré avant include_router pour que le décorateur @limiter.limit
    # trouve app.state.limiter au moment des requêtes
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # CORS allowlist — Pitfall 7 : add_middleware AVANT include_router
    # Ordre LIFO FastAPI : dernier middleware ajouté = premier traité → CORS en premier
    # allow_credentials=False : endpoint public, pas de cookie (T-05-09)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CHAT_CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    # Routers existants (Phase 1-4)
    app.include_router(health.router)
    app.include_router(admin_ingest.router)
    app.include_router(admin_search.router)
    app.include_router(admin_agent.router)

    # Router public Phase 5 — CHAN-03
    app.include_router(chat.router)

    # Router inbox humaine Phase 5 — HAND-01, HAND-02
    app.include_router(admin_inbox.router)

    # Router dashboard Phase 6 — DASH-01, DASH-02
    app.include_router(admin_dashboard.router)

    # Router channels Phase 7 — CHAN-04/CHAN-05
    app.include_router(channels_router.router)

    # StaticFiles — widget IIFE + inbox SPA (T-05-24 : zero CDN tiers, self-hosted)
    # Mounts conditionnels : si dist absent en dev (frontend non buildé), ne pas casser
    # le démarrage local — les tests n'ont pas de dist
    if os.path.isdir(settings.WIDGET_STATIC_DIR):
        app.mount(
            "/widget",
            StaticFiles(directory=settings.WIDGET_STATIC_DIR),
            name="widget",
        )

    if os.path.isdir(settings.INBOX_STATIC_DIR):
        app.mount(
            "/admin-inbox",
            StaticFiles(directory=settings.INBOX_STATIC_DIR, html=True),
            name="inbox",
        )

    return app


app = create_app()
