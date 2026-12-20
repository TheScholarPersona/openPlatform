"""ACCEPTANCE_CRITERIA "redacted structured logs": secrets and personal data never reach log output."""

import json
import logging

from eventflow_store.logs import JsonFormatter


def _format(msg: str, **extra: object) -> dict:
    record = logging.LogRecord("eventflow.test", logging.WARNING, __file__, 1, msg, None, None)
    for k, v in extra.items():
        setattr(record, k, v)
    return json.loads(JsonFormatter().format(record))


def test_sensitive_fields_and_emails_are_redacted():
    out = _format("login failed for kim@eventflow.test",
                  password="synthetic-test-password", csrfToken="abc", cookie="session=xyz",
                  headers={"Authorization": "Bearer t", "Idempotency-Key": "k-123", "Origin": "http://localhost:3000"},
                  payload={"remainingMinutes": 15, "note": "call dj@eventflow.test"}, correlationId="c-1")
    text = json.dumps(out)
    for secret in ("synthetic-test-password", "abc", "session=xyz", "Bearer t", "k-123", "kim@", "dj@"):
        assert secret not in text
    assert out["msg"] == "login failed for [email]"
    assert out["password"] == out["csrfToken"] == out["cookie"] == "[redacted]"
    assert out["headers"]["Authorization"] == "[redacted]" and out["headers"]["Origin"] == "http://localhost:3000"
    assert out["payload"] == {"remainingMinutes": 15, "note": "call [email]"}
    assert out["correlationId"] == "c-1" and out["level"] == "WARNING"


def test_exception_text_is_redacted():
    try:
        raise ValueError("duplicate user bestman@eventflow.test")
    except ValueError:
        import sys

        record = logging.LogRecord("eventflow.test", logging.ERROR, __file__, 1, "boom", None, sys.exc_info())
    out = json.loads(JsonFormatter().format(record))
    assert "bestman@" not in out["exc"] and "[email]" in out["exc"]
