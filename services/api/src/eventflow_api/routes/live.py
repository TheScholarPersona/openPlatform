"""Snapshot endpoint and the live channel ``/ws/events/{eventId}``."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from eventflow_store.facts import NOTIFY_CHANNEL

from ..commands import snapshot
from ..context import SESSION_COOKIE, User, current_user, lookup_session, membership, read_conn, wall
from ..errors import ApiError

router = APIRouter(tags=["live"])
ws_router = APIRouter(tags=["live"])
HEARTBEAT_SECONDS = 20.0


@router.get("/events/{event_id}/snapshot")
def get_snapshot(event_id: uuid.UUID, request: Request, user: Annotated[User, Depends(current_user)]) -> dict[str, Any]:
    with read_conn(request) as conn:
        member = membership(conn, event_id, user)
        return snapshot.build(conn, event_id, member, wall(request))


def _authorize(websocket: WebSocket, event_id: uuid.UUID) -> tuple[int, int]:
    """Returns (close code or 0, current sequence)."""
    origin = websocket.headers.get("origin")
    if origin not in websocket.app.state.settings.allowed_origins:
        return 4403, 0
    request_wall = websocket.app.state.wall
    with websocket.app.state.pool.connection() as conn:
        user = lookup_session(conn, websocket.cookies.get(SESSION_COOKIE), request_wall())
        if user is None:
            return 4401, 0
        try:
            membership(conn, event_id, user)
        except ApiError:
            return 4404, 0
        row = conn.execute("SELECT last_seq FROM events WHERE id = %s", (event_id,)).fetchone()
    return 0, row["last_seq"] if row else 0


@ws_router.websocket("/ws/events/{event_id}")
async def live(websocket: WebSocket, event_id: uuid.UUID) -> None:
    code, sequence = await run_in_threadpool(_authorize, websocket, event_id)
    if code:
        await websocket.close(code=code)
        return
    await websocket.accept()
    hub = websocket.app.state.hub
    queue = hub.subscribe(str(event_id))
    try:
        hello = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        after = int(hello.get("after", 0)) if isinstance(hello, dict) else 0
        await websocket.send_json({"type": "ready", "cursor": sequence, "channel": NOTIFY_CHANNEL,
                                   "listening": hub.connected.is_set()})
        if after < sequence:
            # the client missed facts after its snapshot: fetch a fresh one
            await websocket.send_json({"type": "resync", "cursor": sequence})
        while True:
            try:
                message = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
            except TimeoutError:
                await websocket.send_json({"type": "ping"})
                continue
            kind = "resync" if message.get("kind") == "Resync" else "invalidate"
            await websocket.send_json({"type": kind, "cursor": message.get("seq"), "kind": message.get("kind")})
    except (WebSocketDisconnect, TimeoutError, ValueError):
        pass
    finally:
        hub.unsubscribe(str(event_id), queue)
        with contextlib.suppress(RuntimeError):
            await websocket.close()


