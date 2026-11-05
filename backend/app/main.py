"""FastAPI entrypoint: API under /api, built frontend served at /."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .db import run_migrations
from .logging_setup import setup_logging
from .routers import artists, batches, overview, releases, tracks
from .storage import media_root
from .worker import Worker

log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level)
    media_root()
    run_migrations()
    worker = Worker() if s.worker_enabled else None
    if worker:
        worker.start()
    log.info("started", extra={"ctx": {"data_dir": str(s.data_dir), "default_provider": s.default_provider}})
    yield
    if worker:
        worker.stop()


app = FastAPI(title="AGMS - AI Music Production", version="0.1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")

for module in (overview, artists, batches, tracks, releases):
    app.include_router(module.router, prefix="/api")


@app.exception_handler(ValueError)
async def value_error_handler(request, exc):  # e.g. path escaping media root
    from fastapi.responses import JSONResponse

    return JSONResponse({"detail": str(exc)}, status_code=400)


# ---- SPA ----------------------------------------------------------------------------------
_static = Path(get_settings().static_dir)
if _static.exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        candidate = (_static / path).resolve()
        if path and _static.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_static / "index.html")
