"""HTTP and WebSocket routes."""

from __future__ import annotations

from fastapi import FastAPI


def register(app: FastAPI, prefix: str) -> None:
    from . import events, live, operations, orders, session

    for module in (session, events, orders, live, operations):
        app.include_router(module.router, prefix=prefix)
    app.include_router(live.ws_router)
