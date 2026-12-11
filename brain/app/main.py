"""Leuchtfeuer Brain - FastAPI application."""
from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import REPO_ROOT, settings
from .db import init_db
from .modules import power
from .routers import demo as demo_router
from .routers import public, staff, sync as sync_router, ws

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
log = logging.getLogger("leuchtfeuer")

WEB_DIST = REPO_ROOT / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    settings.media_path.mkdir(parents=True, exist_ok=True)
    log.info(
        "Leuchtfeuer Brain up - node=%s ai_mode=%s embed=%s",
        settings.node_id, settings.ai_mode, settings.embed_backend_resolved,
    )
    task = asyncio.create_task(power.watch_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Leuchtfeuer Brain", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # local network only, no internet exposure
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public.router)
app.include_router(staff.router)
app.include_router(staff.open_router)
app.include_router(sync_router.router)
app.include_router(demo_router.router)
app.include_router(ws.router)

settings.media_path.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.media_path), name="media")


# --------------------------------------------------------------------------- #
# built web app (Plan B: the Brain serves the phones directly)
# --------------------------------------------------------------------------- #
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        candidate = (WEB_DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(WEB_DIST)):
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")

else:

    @app.get("/", include_in_schema=False)
    async def no_web():
        return JSONResponse(
            {
                "ok": True,
                "message": "Brain läuft. Web-App noch nicht gebaut (cd web && npm run build).",
                "api": "/api/health",
            }
        )
