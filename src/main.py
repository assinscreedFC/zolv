from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.agent.checkpointer import close_checkpointer, init_checkpointer
from src.routers import admin_agent, admin_ingest, health
from src.routers import search as admin_search


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan FastAPI — initialise et ferme le checkpointer psycopg (AGENT-04)."""
    await init_checkpointer()
    yield
    await close_checkpointer()


def create_app() -> FastAPI:
    app = FastAPI(title="Zolv", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(admin_ingest.router)
    app.include_router(admin_search.router)
    app.include_router(admin_agent.router)
    return app


app = create_app()
