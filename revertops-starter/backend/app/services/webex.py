"""
Webex notifications for completed RevertOps transactions.

Builds a short summary message and posts it to Webex, either through:
  1. an incoming webhook URL, or
  2. a bot token + room id (the Webex Messages API).

Uses only the standard library (urllib), so no extra packages are needed.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib import error, request

from app.models import Transaction


class WebexNotificationError(Exception):
    """Raised when sending a Webex notification fails or is misconfigured."""


def format_transaction_message(tx: Transaction) -> str:
    """Build a concise, readable summary for a completed RevertOps transaction."""
    # Webex "markdown": ** is bold, ` is inline code
    lines = [
        f"**RevertOps Change Update — `{tx.status}`**",
        f"- **Transaction ID:** `{tx.id}`",
        f"- **Device:** `{tx.device_id}`",
        f"- **Actor:** `{tx.actor}`",
        f"- **Reason:** {tx.reason}",
    ]
    # Optional lines: only shown when they have something to say
    if tx.snapshot_id:
        lines.append(f"- **Snapshot ID:** `{tx.snapshot_id}`")
    # "is not None" (not just "if") so a False value still shows up:
    # "Rollback Verified: False" is important information
    if tx.rollback_verified is not None:
        lines.append(f"- **Rollback Verified:** `{tx.rollback_verified}`")
    if tx.error:
        lines.append(f"- **Error:** {tx.error}")
    return "\n".join(lines)


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float = 5.0) -> None:
    """POST a JSON body to a URL. Returns nothing on success; raises
    WebexNotificationError on any kind of failure."""
    # urllib needs the body as bytes, not a dict
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(url=url, data=data, headers=headers, method="POST")
    try:
        # timeout stops the whole transaction from hanging if Webex is slow
        with request.urlopen(req, timeout=timeout) as resp:
            # Anything outside 200-299 is treated as a failure
            if not (200 <= resp.status < 300):
                raise WebexNotificationError(f"Webex returned unexpected HTTP status {resp.status}")
    # ORDER MATTERS in the except blocks below: HTTPError is a kind of
    # URLError, and URLError is a kind of OSError, so the most specific
    # one has to come first.
    except error.HTTPError as exc:
        # Webex answered with an error code (400, 401, 404, ...).
        # Read the response body, since it usually explains what went wrong.
        body = exc.read().decode("utf-8", errors="replace")
        raise WebexNotificationError(f"Webex HTTP {exc.code}: {body}") from exc
    except error.URLError as exc:
        # Couldn't reach Webex at all (DNS failure, connection refused, ...)
        raise WebexNotificationError(f"Webex network error: {exc.reason}") from exc
    except OSError as exc:
        # Catch-all for other low-level errors, such as a timeout mid-request
        raise WebexNotificationError(f"Webex request failed: {exc}") from exc


def send_webex_notification(
    tx: Transaction,
    *,  # everything after this must be passed by keyword
    webhook_url: str | None = None,
    bot_token: str | None = None,
    room_id: str | None = None,
    timeout: float = 5.0,
) -> None:
    """
    Send a transaction notification to Webex via incoming webhook or Bot Messages API.
    Intended for the canonical `build_change_router(..., notifier=send_webex_notification)`.
    """
    # Work out each setting: an argument passed in wins; otherwise fall back to
    # the environment variable (empty string if unset). .strip() removes stray
    # spaces or newlines, so a blank value counts as "not set".
    resolved_webhook = (webhook_url if webhook_url is not None else os.getenv("WEBEX_WEBHOOK_URL", "")).strip()
    resolved_token = (bot_token if bot_token is not None else os.getenv("WEBEX_BOT_TOKEN", "")).strip()
    resolved_room = (room_id if room_id is not None else os.getenv("WEBEX_ROOM_ID", "")).strip()

    markdown_msg = format_transaction_message(tx)

    # Option 1: incoming webhook (simplest). The URL itself acts as the
    # credential, so no Authorization header is needed.
    if resolved_webhook:
        _post_json(
            resolved_webhook,
            {"markdown": markdown_msg},
            headers={"Content-Type": "application/json"},
            timeout=timeout,
        )
        return  # done; don't also try option 2

    # Option 2: Webex Messages API with a bot. Needs BOTH the bot's token
    # and the id of the room to post into.
    if resolved_token and resolved_room:
        _post_json(
            "https://webexapis.com/v1/messages",
            {"roomId": resolved_room, "markdown": markdown_msg},
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {resolved_token}",  # how the bot proves who it is
            },
            timeout=timeout,
        )
        return

    # Neither option is configured. Fail loudly with a message saying how to fix it.
    raise WebexNotificationError(
        "Webex is not configured: set WEBEX_WEBHOOK_URL or both WEBEX_BOT_TOKEN and WEBEX_ROOM_ID"
    )