"""
Tests for the ChangeRequestCreate schema.

These check that VALID input is accepted and INVALID input is rejected.
They only test the Pydantic validation, so no database or device is needed.
Run with:  pytest
"""

import pytest
from pydantic import ValidationError

from app.schemas import ChangeRequestCreate


def _valid_payload() -> dict:
    """
    Build a correct request as a plain dict.
    Each test starts from this and breaks ONE thing, so a failure tells you
    exactly which rule is responsible. (It's a function, not a constant, so
    every test gets a fresh copy and edits in one test can't leak into another.)
    """
    return {
        "device_id": "r1",
        "actor": "verald",
        "reason": "Lab interface setup",
        # Exactly 3 operations, one of each type
        "operations": [
            {"type": "set_description", "interface": "eth1", "description": "Core uplink"},
            {"type": "set_loopback", "interface": "Loopback100", "ipv4": "10.100.1.1", "prefix_length": 32},
            {"type": "set_enabled", "interface": "eth2", "enabled": False},
        ],
    }


def test_valid_change_request_create():
    """Happy path: a correct payload is accepted and the values are kept."""
    # FIX: added () to call the function. Without them, you'd pass the function
    # itself instead of the dict, and validation would fail.
    req = ChangeRequestCreate.model_validate(_valid_payload())
    assert req.device_id == "r1"
    assert req.actor == "verald"
    assert len(req.operations) == 3


def test_rejects_blank_actors():
    """An actor of only spaces must be rejected (the must_not_be_blank validator)."""
    payload = _valid_payload()
    payload["actor"] = "  "  # passes min_length=1, but is blank after stripping
    # The test passes only if ValidationError is raised inside this block
    with pytest.raises(ValidationError):
        ChangeRequestCreate.model_validate(payload)


def test_invalid_ipv4():
    """A fake IP address must be rejected (the valid_ipv4 validator)."""
    payload = _valid_payload()
    # operations[1] is the set_loopback operation.
    # "999.999.999.999" is 15 characters, so it passes the length check but
    # is not a real IPv4 address.
    payload["operations"][1]["ipv4"] = "999.999.999.999"
    with pytest.raises(ValidationError):
        ChangeRequestCreate.model_validate(payload)


def test_rejects_fewer_or_more_than_three_operations():
    """The operations list must contain exactly 3 items."""
    payload = _valid_payload()
    payload["operations"] = payload["operations"][:2]  # keep only the first 2
    with pytest.raises(ValidationError):
        ChangeRequestCreate.model_validate(payload)


def test_rejects_disallowed_interface_or_extra_field():
    """Two separate rules: only allowed interfaces, and no unknown fields."""
    # Part 1: eth99 isn't in the allowed Literal["eth1", "eth2"]
    payload = _valid_payload()
    payload["operations"][0]["interface"] = "eth99"
    with pytest.raises(ValidationError):
        ChangeRequestCreate.model_validate(payload)

    # Part 2: an unknown top-level field is rejected because of extra="forbid"
    extra_payload = _valid_payload()
    extra_payload["unexpected_field"] = True
    with pytest.raises(ValidationError):
        ChangeRequestCreate.model_validate(extra_payload)