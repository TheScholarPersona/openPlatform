"""The committed OpenAPI document (source of the typed web client) matches the API."""

import json

from eventflow_api.openapi import document
from tests.conftest import ROOT


def test_committed_openapi_matches_the_application():
    committed = json.loads((ROOT / "apps/web/src/api/openapi.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(document(), sort_keys=True)), (
        "API changed: run `make openapi` and commit apps/web/src/api/openapi.json and schema.d.ts")


def test_every_mutation_is_documented_with_its_path():
    paths = document()["paths"]
    for path in ("/api/v1/events/{event_id}/proposals/{proposal_id}/approve", "/api/v1/events/{event_id}/requests",
                 "/api/v1/events/{event_id}/notifications/{notification_id}/ack",
                 "/api/v1/events/{event_id}/orders/{order_id}/forecast"):
        assert "post" in paths[path]
