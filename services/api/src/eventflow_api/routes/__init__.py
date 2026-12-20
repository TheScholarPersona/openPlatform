"""HTTP and WebSocket routes."""

from __future__ import annotations

from fastapi import FastAPI


def register(app: FastAPI, prefix: str) -> None:
    """Attach feature routers. Added task by task."""
    del app, prefix
