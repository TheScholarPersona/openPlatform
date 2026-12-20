"""HTTP and WebSocket routes."""

from __future__ import annotations

from fastapi import FastAPI


def register(app: FastAPI, prefix: str) -> None:
    from . import coordination, events, live, operations, orders, session

    for module in (session, events, orders, coordination, live, operations):
        app.include_router(module.router, prefix=prefix)
    app.include_router(live.ws_router)
