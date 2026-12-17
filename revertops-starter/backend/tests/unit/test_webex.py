"""
Unit tests for Webex notification formatting and delivery.

Uses monkeypatch to replace urllib.request.urlopen so no real HTTP requests
are sent during testing.
"""

import io
import json
from urllib import error

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import adapter, app
from app.models import Transaction
from app.services.adapter import FakeDeviceState
from app.services.webex import (
    WebexNotificationError,
    format_transaction_message,
    send_webex_notification,
)


class _DummyResponse:
    """A stand-in for the object urlopen() returns.
    The real code only uses it as a context manager (`with ... as resp`) and
    reads resp.status, so those are the only things it needs to provide."""

    def __init__(self, status: int = 200):
        self.status = status

    def __enter__(self):
        return self  # what `as resp` receives

    def __exit__(self, exc_type, exc, tb):
        return False  # False = don't swallow exceptions raised inside the `with`


def _sample_tx(**overrides) -> Transaction:
    """Build a Transaction object in memory (never saved to a database).
    Pass keyword arguments to override any default, e.g. _sample_tx(status="UNRESOLVED")."""
    data = {
        "id": "tx-123",
        "device_id": "r1",
        "actor": "verald",
        "reason": "Lab test change",
        "status": "SUCCESS",
        "snapshot_id": "snap-456",
        "operations_json": "[]",
        "rollback_verified": None,
        "error": None,
        "notification_status": "PENDING",
    }
    data.update(overrides)  # caller's values replace the defaults
    return Transaction(**data)


def test_format_transaction_message_includes_optional_fields_when_present():
    """Snapshot ID, rollback result and error all show up when they have values."""
    tx = _sample_tx(status="UNRESOLVED", rollback_verified=False, error="restore failed")
    msg = format_transaction_message(tx)
    assert "UNRESOLVED" in msg
    assert "tx-123" in msg
    assert "snap-456" in msg
    # rollback_verified=False must still be shown (the code checks "is not None",
    # not just "if", so a False value isn't dropped)
    assert "Rollback Verified:" in msg and "False" in msg
    assert "restore failed" in msg


def test_send_webex_via_webhook(monkeypatch):
    """With a webhook URL, the message is POSTed there with no Authorization header."""
    captured = {}  # the fake urlopen records what it was given, for checking below

    def fake_urlopen(req, timeout=5.0):
        # Same signature as the real urlopen, but nothing goes over the network
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))  # bytes -> dict again
        captured["auth"] = req.headers.get("Authorization")
        return _DummyResponse(status=204)  # 204 No Content is a normal webhook reply

    # Swap in the fake. The path is where the webex module LOOKS UP urlopen
    # ("request.urlopen" inside app.services.webex). monkeypatch undoes the
    # swap automatically when the test ends.
    monkeypatch.setattr("app.services.webex.request.urlopen", fake_urlopen)

    send_webex_notification(
        _sample_tx(),
        webhook_url="https://example.invalid/webex-hook",  # .invalid never resolves, as a safety net
        bot_token="",
        room_id="",
    )

    assert captured["url"] == "https://example.invalid/webex-hook"
    assert "markdown" in captured["body"]   # the payload carries the message text
    assert captured["auth"] is None         # a webhook URL needs no token


def test_send_webex_via_bot_api(monkeypatch):
    """With a bot token + room ID, the message goes to the Webex API with a Bearer token."""
    captured = {}

    def fake_urlopen(req, timeout=5.0):
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["auth"] = req.get_header("Authorization")
        return _DummyResponse(status=200)

    monkeypatch.setattr("app.services.webex.request.urlopen", fake_urlopen)

    # webhook_url="" is passed explicitly (not None), so the environment
    # variable is NOT used as a fallback and the bot path is taken
    send_webex_notification(
        _sample_tx(),
        webhook_url="",
        bot_token="fake-token",
        room_id="room-999",
    )

    assert captured["url"] == "https://webexapis.com/v1/messages"
    assert captured["body"]["roomId"] == "room-999"
    assert captured["auth"] == "Bearer fake-token"


def test_send_webex_raises_when_unconfigured(monkeypatch):
    """With no arguments and no environment variables, it must fail with a clear error."""
    # Remove the variables in case they're set on the machine running the tests.
    # raising=False means "don't complain if it isn't set".
    monkeypatch.delenv("WEBEX_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("WEBEX_BOT_TOKEN", raising=False)
    monkeypatch.delenv("WEBEX_ROOM_ID", raising=False)

    # match= checks that the error message contains this text
    with pytest.raises(WebexNotificationError, match="not configured"):
        send_webex_notification(_sample_tx())


def test_send_webex_wraps_http_error(monkeypatch):
    """A 401 from Webex becomes our own WebexNotificationError, including the status code."""
    def fake_urlopen(req, timeout=5.0):
        # Simulate Webex rejecting the request, the way urlopen reports a 4xx
        raise error.HTTPError(
            url=req.full_url,
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b"invalid token"),  # stands in for the response body
        )

    monkeypatch.setattr("app.services.webex.request.urlopen", fake_urlopen)

    # The error text should include "HTTP 401" (and the body, "invalid token")
    with pytest.raises(WebexNotificationError, match="HTTP 401"):
        send_webex_notification(_sample_tx(), webhook_url="https://example.invalid/hook")


def test_api_change_keeps_notifications_disabled_by_default(monkeypatch):
    """Through the real API, with the env switch unset, no notification is attempted."""
    # Make sure the "enabled" switch is off, whatever the machine's environment says
    monkeypatch.delenv("WEBEX_NOTIFICATIONS_ENABLED", raising=False)

    # Reset the database and fake routers by hand. (The other test files do the
    # same thing in an autouse fixture; this file only needs it for this one test.)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    finally:
        db.close()
    adapter._states = {
        "r1": FakeDeviceState(device_id="r1"),
        "r2": FakeDeviceState(device_id="r2"),
        "r3": FakeDeviceState(device_id="r3"),
    }

    # Send a normal, valid change request
    client = TestClient(app)
    resp = client.post(
        "/api/change-requests",
        json={
            "device_id": "r1",
            "actor": "verald",
            "reason": "Verify default disabled notification",
            "operations": [
                {"type": "set_description", "interface": "eth1", "description": "Core link"},
                {"type": "set_loopback", "interface": "Loopback100", "ipv4": "10.20.30.1", "prefix_length": 32},
                {"type": "set_enabled", "interface": "eth2", "enabled": False},
            ],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ROLLED_BACK"
    assert resp.json()["rollback_verified"] is True
    # _get_notifier() returned None, so the transaction records DISABLED
    # (not FAILED, which would mean it tried to send and couldn't)
    assert resp.json()["notification_status"] == "DISABLED"