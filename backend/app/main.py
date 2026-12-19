"""FastAPI application entrypoint.

Run:  uvicorn app.main:app --port 8000
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, auth, chat, datasets, mcp, providers, reports, settings as settings_api
from app.core.config import REPO_ROOT, settings
from app.database.base import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.report_dir.mkdir(parents=True, exist_ok=True)
    settings.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    (Path(settings.checkpoint_dir).parent / "runs").mkdir(parents=True, exist_ok=True)
    await init_db()
    app.state.checkpoint_dir = settings.checkpoint_dir
    yield


app = FastAPI(
    title="Autonomous Multi-Agent AI Data Analyst",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, chat.router, agents.router, datasets.router,
          providers.router, mcp.router, reports.router, settings_api.router):
    app.include_router(r)


@app.get("/api/health")
async def health():
    return {"ok": True, "version": app.version}
