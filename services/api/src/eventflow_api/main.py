"""FastAPI application factory."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg_pool import ConnectionPool

from eventflow_store.clock import WallClock, wall_now
from eventflow_store.db import create_pool
from eventflow_store.logs import configure

from . import errors
from .live import Hub
from .routes import health
from .settings import Settings

log = logging.getLogger("eventflow.api")
API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None, *, pool: ConnectionPool | None = None,
               wall: WallClock = wall_now, listen: bool = True) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own_pool = pool is None
        app.state.pool = pool or create_pool(settings.database_url)
        hub = getattr(app.state, "hub", None)
        if hub is not None and listen:
            await hub.start(settings.database_url)
        try:
            yield
        finally:
            if hub is not None and listen:
                await hub.stop()
            if own_pool:
                app.state.pool.close()

    app = FastAPI(title="EVENTFLOW API", version="0.1.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.state.settings = settings
    app.state.wall = wall
    app.state.hub = Hub()
    errors.install(app)
    app.include_router(health.router)
    _include_feature_routes(app)
    return app


def _include_feature_routes(app: FastAPI) -> None:
    from .routes import register

    register(app, API_PREFIX)


def run() -> None:
    import uvicorn

    configure(os.environ.get("LOG_LEVEL", "INFO"))
    uvicorn.run(create_app(), host=os.environ.get("API_HOST", "0.0.0.0"),  # noqa: S104 - container port
                port=int(os.environ.get("API_PORT", "8000")), log_config=None, proxy_headers=False)
