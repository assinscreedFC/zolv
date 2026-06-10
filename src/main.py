from fastapi import FastAPI
from src.routers import health
from src.routers import admin_ingest


def create_app() -> FastAPI:
    app = FastAPI(title="Zolv", version="0.1.0")
    app.include_router(health.router)
    app.include_router(admin_ingest.router)
    return app


app = create_app()
