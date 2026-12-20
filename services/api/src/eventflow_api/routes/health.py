"""Health probes: liveness (process) and readiness (database reachable and schema current)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from eventflow_store.migrations import default_dir, discover

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "UP"}


@router.get("/health/ready")
def ready(request: Request) -> JSONResponse:
    expected = max((m.version for m in discover(default_dir())), default=0)
    try:
        with request.app.state.pool.connection(timeout=2) as conn:
            row = conn.execute("SELECT max(version) AS v FROM schema_migrations").fetchone()
    except Exception:
        return JSONResponse({"status": "DOWN", "database": "unreachable"}, status_code=503)
    current = row["v"] if row else None
    if current != expected:
        return JSONResponse({"status": "DOWN", "schema": current, "expected": expected}, status_code=503)
    return JSONResponse({"status": "UP", "schema": current})
