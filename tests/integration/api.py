"""HTTP test client per user: session cookie, CSRF header and Idempotency-Key handling."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient

ORIGIN = "http://localhost:3000"


class Api:
    def __init__(self, app: Any) -> None:
        self.client = TestClient(app, base_url="http://testserver", headers={"Origin": ORIGIN})
        self.client.__enter__()
        self.csrf = ""

    def close(self) -> None:
        self.client.__exit__(None, None, None)

    def login(self, email: str, password: str) -> Api:
        r = self.client.post("/api/v1/session", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        self.csrf = r.json()["csrfToken"]
        return self

    def get(self, path: str, **kw: Any):  # type: ignore[no-untyped-def]
        return self.client.get(f"/api/v1{path}", **kw)

    def post(self, path: str, json: Any = None, *, key: str | None = None, csrf: bool = True,
             headers: dict[str, str] | None = None):  # type: ignore[no-untyped-def]
        h = {"Idempotency-Key": key or f"test-{uuid.uuid4()}"}
        if csrf:
            h["X-CSRF-Token"] = self.csrf
        h.update(headers or {})
        return self.client.post(f"/api/v1{path}", json=json if json is not None else {}, headers=h)

    def put(self, path: str, json: Any = None, *, key: str | None = None):  # type: ignore[no-untyped-def]
        h = {"Idempotency-Key": key or f"test-{uuid.uuid4()}", "X-CSRF-Token": self.csrf}
        return self.client.put(f"/api/v1{path}", json=json, headers=h)


def small_plan(*, name: str = "Small event", activities: list[dict] | None = None,
               resources: list[dict] | None = None, transfers: list[dict] | None = None,
               simulated_now: str | None = "2027-06-12T09:55", execution: dict | None = None) -> dict:
    """Plan document for focused tests (local times in Europe/Berlin)."""
    doc = {
        "format": "eventflow.plan", "version": 1,
        "event": {"name": name, "timezone": "Europe/Berlin", "windowStart": "2027-06-12T09:00",
                  "windowEnd": "2027-06-12T18:00"},
        "resources": resources if resources is not None else [
            {"key": "pat", "name": "Pat", "kind": "person", "capacity": 1}],
        "transfers": transfers or [],
        "activities": activities if activities is not None else [
            {"key": "a", "title": "Setup A", "start": "2027-06-12T10:00", "minutes": 30,
             "resources": [{"key": "pat"}]},
            {"key": "b", "title": "Setup B", "start": "2027-06-12T10:00", "minutes": 30,
             "resources": [{"key": "pat"}]},
        ],
    }
    if simulated_now:
        doc["clock"] = {"simulatedNow": simulated_now}
    if execution:
        doc["execution"] = execution
    return doc
