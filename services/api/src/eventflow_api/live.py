"""Live invalidation hub: one PostgreSQL LISTEN connection per API process fans out to WebSockets.

Messages carry only an event id, a cursor (fact sequence) and a kind; clients re-read the role-filtered
snapshot, so nothing scoped can leak through the channel.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections import defaultdict
from typing import Any

import psycopg

from eventflow_store.facts import NOTIFY_CHANNEL

log = logging.getLogger("eventflow.live")
QUEUE_SIZE = 256


class Hub:
    def __init__(self) -> None:
        self.subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._task: asyncio.Task[None] | None = None
        self.connected = asyncio.Event()

    async def start(self, url: str) -> None:
        self._task = asyncio.create_task(self._run(url))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def subscribe(self, event_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(QUEUE_SIZE)
        self.subscribers[event_id].add(queue)
        return queue

    def unsubscribe(self, event_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self.subscribers[event_id].discard(queue)
        if not self.subscribers[event_id]:
            self.subscribers.pop(event_id, None)

    def publish(self, message: dict[str, Any]) -> None:
        for queue in list(self.subscribers.get(message["eventId"], ())):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                # slow client: tell it to resynchronise from a fresh snapshot
                with contextlib.suppress(asyncio.QueueEmpty):
                    while True:
                        queue.get_nowait()
                queue.put_nowait({**message, "kind": "Resync"})

    async def _run(self, url: str) -> None:
        delay = 0.5
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
                    await conn.execute(f"LISTEN {NOTIFY_CHANNEL}")
                    self.connected.set()
                    delay = 0.5
                    async for note in conn.notifies():
                        try:
                            self.publish(json.loads(note.payload))
                        except (ValueError, KeyError):
                            log.warning("ignored malformed notification")
            except asyncio.CancelledError:
                raise
            except Exception:
                self.connected.clear()
                log.warning("live listener disconnected; reconnecting", exc_info=True)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 10)
