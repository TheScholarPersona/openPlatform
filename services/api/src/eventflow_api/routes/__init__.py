"""HTTP and WebSocket routes."""

from __future__ import annotations

from fastapi import FastAPI


def register(app: FastAPI, prefix: str) -> None:
    from . import events, orders, session

    for module in (session, events, orders):
        app.include_router(module.router, prefix=prefix)
