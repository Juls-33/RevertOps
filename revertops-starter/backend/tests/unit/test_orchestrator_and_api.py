"""
End-to-end tests for the change-transaction flow.

Each test sends a change request (through the API, or by calling
execute_change directly) and checks one of the four possible outcomes:

    SUCCESS          everything applied and verified
    ROLLED_BACK      something failed, device restored to its original state
    FAILED_NO_CHANGE couldn't even start (e.g. lock failed), nothing changed
    UNRESOLVED       rollback itself failed, a human must check the device

The "fail_*" switches on the fake device are used to force each outcome.
"""

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import adapter, app
from app.schemas import ChangeRequestCreate
from app.services.adapter import FakeDeviceState
from app.services.orchestrator import execute_change


@pytest.fixture(autouse=True)  # runs automatically before every test
def reset_state():
    """Clean database + fresh fake routers, so tests can't affect each other."""
    Base.metadata.create_all(bind=engine)

    # Empty every table. reversed(sorted_tables) deletes child tables before
    # the parent tables they reference, so foreign keys don't block deletion.
    db = SessionLocal()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    finally:
        db.close()

    # Brand-new routers also clear any fail_* switches a previous test turned on
    adapter._states = {
        "r1": FakeDeviceState(device_id="r1"),
        "r2": FakeDeviceState(device_id="r2"),
        "r3": FakeDeviceState(device_id="r3"),
    }
    yield  # the test runs here


def _change_payload(device_id: str = "r1") -> dict:
    """A valid change request for the given device: exactly 3 operations,
    one of each type."""
    return {
        "device_id": device_id,
        "actor": "verald",
        "reason": "Configure lab interfaces",
        "operations": [
            {"type": "set_description", "interface": "eth1", "description": "Core link"},
            {"type": "set_loopback", "interface": "Loopback100", "ipv4": "10.20.30.1", "prefix_length": 32},
            {"type": "set_enabled", "interface": "eth2", "enabled": False},
        ],
    }


def test_post_change_success_and_query_endpoints():
    """Happy path: submit a change, then read back its results from the query endpoints."""
    client = TestClient(app)
    resp = client.post("/api/changes", json=_change_payload("r1"))
    assert resp.status_code == 201  # 201 Created

    body = resp.json()
    tx_id = body["id"]
    snap_id = body["snapshot_id"]
    assert body["status"] == "SUCCESS"
    assert body["rollback_verified"] is None  # no rollback was needed
    assert body["error"] is None
    assert snap_id is not None                # a backup was taken
    # All three steps succeeded
    assert [op["status"] for op in body["operations"]] == ["APPLIED", "APPLIED", "APPLIED"]

    # Verify adapter state updated and lock released
    # (check the fake device directly: did the changes really land?)
    state = adapter.get_state("r1")
    assert state.locked is False
    assert state.interfaces["eth1"]["description"] == "Core link"
    assert state.interfaces["Loopback100"]["ipv4"] == "10.20.30.1"
    assert state.interfaces["eth2"]["enabled"] is False

    # Check GET /api/transactions/{id}, /api/snapshots/{id}, /api/audit-events
    # The transaction can be fetched again by id
    tx_resp = client.get(f"/api/transactions/{tx_id}")
    assert tx_resp.status_code == 200
    assert tx_resp.json()["id"] == tx_id

    # The snapshot has a SHA-256 checksum (always 64 hex characters)
    # and its managed XML uses our namespace
    snap_resp = client.get(f"/api/snapshots/{snap_id}")
    assert snap_resp.status_code == 200
    assert len(snap_resp.json()["checksum"]) == 64
    assert "urn:revertops:lab" in snap_resp.json()["managed_xml"]

    # The audit log recorded the key steps for this transaction
    audit_resp = client.get("/api/audit-events", params={"transaction_id": tx_id})
    assert audit_resp.status_code == 200
    events = [e["event"] for e in audit_resp.json()]
    assert "snapshot.captured" in events
    assert "transaction.verified" in events
    assert "datastore.unlocked" in events


def test_transaction_rolled_back_on_operation_failure():
    """Operation 2 fails -> device is restored and the outcome is ROLLED_BACK."""
    client = TestClient(app)
    # Fail on the 2nd operation
    adapter.get_state("r1").fail_apply_at_op_index = 2

    # Still 201: the request was processed; the failure is described in the body
    resp = client.post("/api/changes", json=_change_payload("r1"))
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "ROLLED_BACK"
    assert body["rollback_verified"] is True   # restore ran AND was checked
    assert body["error"] is not None           # keeps the original failure reason
    # Step 1 worked, step 2 failed, step 3 never ran
    assert [op["status"] for op in body["operations"]] == ["APPLIED", "FAILED", "PENDING"]

    # Device should be restored to original default state and unlocked
    # (step 1's description change was undone, and step 2's IP never stuck)
    state = adapter.get_state("r1")
    assert state.locked is False
    assert state.interfaces["eth1"]["description"] == "Uplink to core"
    assert state.interfaces["Loopback100"]["ipv4"] is None


def test_transaction_failed_no_change_when_lock_fails():
    """If the device can't be locked, nothing is touched and no backup is taken."""
    client = TestClient(app)
    adapter.get_state("r2").fail_lock = True

    resp = client.post("/api/changes", json=_change_payload("r2"))
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "FAILED_NO_CHANGE"
    assert body["snapshot_id"] is None          # failed before the snapshot step
    assert body["rollback_verified"] is None    # no rollback, nothing to roll back
    assert adapter.get_state("r2").locked is False


def test_transaction_unresolved_when_rollback_verification_fails():
    """Operation 1 fails AND the rollback fails -> the device state is unknown."""
    client = TestClient(app)
    # Make the very first operation fail, which triggers a rollback...
    adapter.get_state("r3").fail_apply_at_op_index = 1
    # ...and make that rollback fail too (restore_managed raises).
    # NOTE: this exercises the "rollback itself errored" path. The test name
    # mentions verification failing, which is a different path (restore runs
    # but verify() returns False); both end in UNRESOLVED.
    adapter.get_state("r3").fail_restore = True

    resp = client.post("/api/changes", json=_change_payload("r3"))
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "UNRESOLVED"
    assert body["rollback_verified"] is False
    # The lock is released even in the worst case (the finally block ran)
    assert adapter.get_state("r3").locked is False


def test_notification_failure_does_not_alter_transaction_status():
    """A broken notifier must not turn a successful change into a failure."""
    # Imported here, inside the test, rather than at the top of the file
    from app.main import seed_devices

    # No API this time: open a database session and call execute_change directly
    db = SessionLocal()
    try:
        seed_devices(db)  # the DB was emptied by reset_state, so re-create r1-r3
        req = ChangeRequestCreate.model_validate(_change_payload("r1"))

        def broken_notifier(_tx):
            # Pretend the notification service (e.g. a webhook) is down
            raise RuntimeError("Webex webhook down")

        tx = execute_change(db, adapter, req, notifier=broken_notifier)
        assert tx.status == "SUCCESS"                # change outcome is unaffected
        assert tx.notification_status == "FAILED"    # but the notification failure is recorded
    finally:
        db.close()  # always release the database connection