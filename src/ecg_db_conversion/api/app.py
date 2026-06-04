"""FastAPI application factory + lifespan wiring."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .. import __version__
from ..config import get_settings
from ..jobs.store import JobStore
from ..jobs.worker import start_workers
from .routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("ecg_db_conversion")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.ensure_dirs()
    store = JobStore(settings.db_path)
    app.state.store = store
    app.state.workers = start_workers(settings, store)
    logger.info(
        "ecg-db-conversion %s up: data=%s workers=%d auth=%s ocr=%s",
        __version__,
        settings.data_dir,
        settings.worker_concurrency,
        settings.auth_enabled,
        settings.ocr_enabled,
    )
    try:
        yield
    finally:
        for task in app.state.workers:
            task.cancel()
        store.close()
        logger.info("ecg-db-conversion shut down")


def create_app() -> FastAPI:
    app = FastAPI(
        title="ecg-db-conversion",
        version=__version__,
        description="Convert paper / PDF / image ECGs into per-lead signal datasets.",
        lifespan=lifespan,
    )
    app.include_router(router)
    return app


app = create_app()
