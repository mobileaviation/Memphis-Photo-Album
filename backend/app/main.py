"""FastAPI entry point for the MeMenTos API."""
from __future__ import annotations

import logging
import asyncio
import threading
from contextlib import suppress
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from .config import PROJECT_DIR, settings
from .database import Base, SessionLocal, engine
from .routers import api_router
from .seed import seed_database
from .migrations import upgrade_schema
from .notifications import initialize_push, run_push_worker
from .piwigo_import import initialize_imports, shutdown_imports
from .faces import initialize_face_scans, run_face_worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("photoalbum")

FRONTEND_DIST = PROJECT_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.media_root.mkdir(parents=True, exist_ok=True)
    log.info("Connecting to database ...")
    Base.metadata.create_all(bind=engine)
    upgrade_schema(engine)
    with SessionLocal() as db:
        seed_database(db)
    initialize_push()
    initialize_imports()
    initialize_face_scans()
    face_stop = threading.Event()
    face_worker = asyncio.create_task(run_face_worker(face_stop))
    push_worker = asyncio.create_task(run_push_worker())
    log.info("API ready. Media stored in %s", settings.media_root)
    try:
        yield
    finally:
        face_stop.set()
        await face_worker
        shutdown_imports()
        push_worker.cancel()
        with suppress(asyncio.CancelledError):
            await push_worker


app = FastAPI(
    title="MeMenTos API",
    description="Photo album and manager with album-scoped roles.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(api_router, prefix="/api")


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database = "up"
    except Exception as exc:  # pragma: no cover - diagnostics only
        database = f"down: {exc}"
    return {"status": "ok", "database": database, "app": settings.app_name}


@app.get("/", include_in_schema=False)
def index():
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file, headers={"Cache-Control": "no-cache"})
    return JSONResponse(
        {
            "app": settings.app_name,
            "message": "API is running. Build the Vue frontend or start the Vite dev server.",
            "docs": "/docs",
            "health": "/api/health",
        }
    )


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
        raise HTTPException(status_code=404, detail="Not found.")
    if FRONTEND_DIST.is_dir():
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found.")
        if candidate.is_file():
            if full_path in ("sw.js", "startup.js", "push-events.js", "manifest.webmanifest"):
                media_type = "application/manifest+json" if full_path == "manifest.webmanifest" else "application/javascript"
                return FileResponse(candidate, media_type=media_type, headers={"Cache-Control": "no-cache"})
            if full_path == "index.html":
                return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
            return FileResponse(candidate)
        if full_path.startswith("assets/") or full_path in ("sw.js", "startup.js", "push-events.js", "manifest.webmanifest"):
            raise HTTPException(status_code=404, detail="Not found.")
        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file, headers={"Cache-Control": "no-cache"})
    raise HTTPException(status_code=404, detail="Not found.")
