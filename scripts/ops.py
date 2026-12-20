#!/usr/bin/env python3
"""Coordinator operations from a terminal (docs/RUNBOOK.md). Standard library only.

Uses the same API, authorization, CSRF and idempotency checks as the web app; it has no extra rights.
The password is read from EVENTFLOW_PASSWORD or prompted; it is never stored.

  scripts/ops.py events
  scripts/ops.py status   EVENT_ID          workflow, revision, facts, last job, open alerts, dispatch
  scripts/ops.py pause    EVENT_ID          stop delivering messages for this event (facts keep recording)
  scripts/ops.py resume   EVENT_ID
  scripts/ops.py messages EVENT_ID [STATUS] parked (default) or pending messages with their last error
  scripts/ops.py replay   EVENT_ID MESSAGE_ID   re-deliver a parked message under its original ID
  scripts/ops.py snapshot EVENT_ID FILE     save the current snapshot as JSON
  scripts/ops.py export   EVENT_ID FILE     save the plan export (.json or .csv by file name)
  scripts/ops.py rollback EVENT_ID REVISION  propose an earlier revision again (approve it in the control room)
  scripts/ops.py clock    EVENT_ID LOCAL_TIME [RATE]  set a simulated run clock, e.g. 2027-06-12T16:45 0
"""

from __future__ import annotations

import getpass
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from typing import Any

API = os.environ.get("EVENTFLOW_API", "http://127.0.0.1:8000")
ORIGIN = os.environ.get("EVENTFLOW_ORIGIN", "http://localhost:3000")
EMAIL = os.environ.get("EVENTFLOW_EMAIL", "coordinator@eventflow.test")
if not API.startswith(("http://", "https://")):
    sys.exit("EVENTFLOW_API must be an http(s) URL")


class Client:
    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf = ""

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, bytes]:
        headers = {"Origin": ORIGIN, "Accept": "application/json"}
        data = None
        if method != "GET":
            headers |= {"X-CSRF-Token": self.csrf, "Idempotency-Key": f"ops-{uuid.uuid4()}",
                        "Content-Type": "application/json"}
            data = json.dumps(body if body is not None else {}).encode()
        url = f"{API}/api/v1{path}"  # scheme checked at import: http(s) only
        req = urllib.request.Request(url, data=data, method=method, headers=headers)  # noqa: S310
        try:
            with self.opener.open(req, timeout=30) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def json(self, method: str, path: str, body: Any = None) -> Any:
        status, raw = self.call(method, path, body)
        if status >= 400:
            sys.exit(f"{method} {path}: HTTP {status} {raw.decode(errors='replace')}")
        return json.loads(raw) if raw else None

    def login(self) -> None:
        password = os.environ.get("EVENTFLOW_PASSWORD") or getpass.getpass(f"Password for {EMAIL}: ")
        self.csrf = self.json("POST", "/session", {"email": EMAIL, "password": password})["csrfToken"]


def main(argv: list[str]) -> None:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    c = Client()
    c.login()
    show = lambda value: print(json.dumps(value, indent=2, ensure_ascii=False))  # noqa: E731
    if cmd == "events":
        show([{"eventId": e.get("eventId") or e.get("id"), "name": e.get("name"), "role": e.get("role")}
              for e in c.json("GET", "/events")])
    elif cmd == "status":
        snap = c.json("GET", f"/events/{args[0]}/snapshot")
        show({k: snap.get(k) for k in ("name", "revision", "factsVersion", "sequence", "workflow", "lastJob",
                                       "dispatchPaused", "alerts", "pendingApprovals")})
    elif cmd in ("pause", "resume"):
        show(c.json("POST", f"/events/{args[0]}/dispatch", {"paused": cmd == "pause"}))
    elif cmd == "messages":
        status = args[1] if len(args) > 1 else "PARKED"
        show(c.json("GET", f"/events/{args[0]}/messages?status={status}"))
    elif cmd == "replay":
        show(c.json("POST", f"/events/{args[0]}/messages/{args[1]}/replay"))
    elif cmd == "rollback":
        snap = c.json("GET", f"/events/{args[0]}/snapshot")
        show(c.json("POST", f"/events/{args[0]}/rollback", {"baseRevision": snap["revision"],
                                                             "factsVersion": snap["factsVersion"],
                                                             "targetRevision": int(args[1])}))
    elif cmd == "clock":
        rate = int(args[2]) if len(args) > 2 else 1
        show(c.json("POST", f"/events/{args[0]}/clock", {"simulatedNow": args[1], "rate": rate}))
    elif cmd == "snapshot":
        with open(args[1], "w", encoding="utf-8") as f:
            json.dump(c.json("GET", f"/events/{args[0]}/snapshot"), f, indent=2, ensure_ascii=False)
        print(f"saved {args[1]}")
    elif cmd == "export":
        kind = "csv" if args[1].endswith(".csv") else "json"
        status, raw = c.call("GET", f"/events/{args[0]}/export.{kind}")
        if status != 200:
            sys.exit(f"export: HTTP {status}")
        with open(args[1], "wb") as f:
            f.write(raw)
        print(f"saved {args[1]}")
    else:
        sys.exit(f"unknown command {cmd!r}; see --help")


if __name__ == "__main__":
    main(sys.argv[1:])
