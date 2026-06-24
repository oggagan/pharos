"""FastAPI entrypoint for the Pharos demo backend."""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import MemorySaver

from app.api import admin, chat
from app.config import settings
from app.core.observability import setup_tracing
from app.graph.build import build_graph

_WEB_DIR = Path(__file__).resolve().parents[2] / "web"

setup_tracing()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Persistent conversation memory: an on-disk SQLite checkpointer so a deploy/restart does NOT
    # wipe in-flight conversations. Falls back to in-memory if the optional dep is unavailable.
    try:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        os.makedirs(os.path.dirname(settings.checkpoints_db), exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(settings.checkpoints_db) as saver:
            try:
                await saver.setup()
            except Exception:
                pass
            app.state.graph = build_graph(checkpointer=saver)
            yield
            return
    except Exception:
        app.state.graph = build_graph(checkpointer=MemorySaver())
        yield


app = FastAPI(title="Pharos", version="0.1.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)

_origins = ["*"] if settings.cors_origins.strip() == "*" else [
    o.strip() for o in settings.cors_origins.split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "pharos", "provider": settings.llm_provider}


# Serve the chat UI (same origin as /api). Mounted last so it does not shadow the API routes.
if _WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_WEB_DIR), html=True), name="web")
