"""Exercise the integrated HTTP endpoints without a Docker dependency.

Run in fake mode with a disposable database (fixtures delete test rows).
"""
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import adapter, app
from app.models import Snapshot
from app.services.adapter import FakeDeviceState, FakeNetconfAdapter, FakeNetconfSession


@pytest.fixture(autouse=True)
def reset_state():
    assert isinstance(adapter, FakeNetconfAdapter), "Run unit tests in fake mode"
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    adapter._states = {f"r{i}": FakeDeviceState(device_id=f"r{i}") for i in (1, 2, 3)}


def body(enabled=True):
    return {"device_id": "r1", "actor": "test", "reason": "integration test", "operations": [
        {"type": "set_description", "interface": "eth1", "description": "New uplink"},
        {"type": "set_loopback", "interface": "Loopback100", "ipv4": "10.255.0.1", "prefix_length": 32},
        {"type": "set_enabled", "interface": "eth2", "enabled": enabled},
    ]}


def managed(device="r1"):
    with adapter.session(device) as session:
        return session.read_managed()


def submit(payload):
    response = TestClient(app).post("/api/change-requests", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_manual_snapshot_and_history():
    client = TestClient(app)
    response = client.post("/api/devices/r1/snapshots")
    assert response.status_code == 200, response.text
    snap = response.json()
    assert client.get("/api/devices/r1/snapshots").json() == [snap]
    assert "managed-interfaces" in client.get(f"/api/snapshots/{snap['id']}").json()["managed_xml"]
    with SessionLocal() as db:
        row = db.get(Snapshot, snap["id"])
        assert sha256(row.running_xml.encode()).hexdigest() == snap["checksum"]
    assert client.get("/api/audit-logs").json()[0]["event"] == "SNAPSHOT_CREATED"


def test_success_snapshot_is_durable_before_write(monkeypatch):
    original_apply = FakeNetconfSession.apply
    def apply(self, op, step_index=1):
        with SessionLocal() as db:
            assert db.query(Snapshot).count() == 1
        return original_apply(self, op, step_index)
    monkeypatch.setattr(FakeNetconfSession, "apply", apply)
    others = managed("r2"), managed("r3")
    tx = submit(body())
    assert tx["status"] == "SUCCESS" and tx["rollback_verified"] is None
    assert [o["status"] for o in tx["operations"]] == ["APPLIED"] * 3
    assert managed()["eth1"]["description"] == "New uplink"
    assert managed()["Loopback100"]["ipv4"] == "10.255.0.1"
    assert (managed("r2"), managed("r3")) == others
    client = TestClient(app)
    assert client.get(f"/api/change-requests/{tx['id']}").json() == tx
    assert client.get("/api/change-requests").json() == [tx]
    assert client.get("/api/audit-logs").json()[0]["event"] == "TRANSACTION_FINISHED"


def test_policy_rollback():
    original = managed()
    tx = submit(body(False))
    assert tx["status"] == "ROLLED_BACK" and tx["rollback_verified"] is True
    assert tx["operations"][2]["status"] == "FAILED_VALIDATION"
    assert managed() == original and not adapter.get_state("r1").locked


def test_partial_rpc_failure_rolls_back():
    original = managed()
    adapter.get_state("r1").fail_apply_at_op_index = 2
    tx = submit(body())
    assert tx["status"] == "ROLLED_BACK" and tx["rollback_verified"] is True
    assert [o["status"] for o in tx["operations"]] == ["APPLIED", "FAILED", "PENDING"]
    assert managed() == original


@pytest.mark.parametrize("flag", ["fail_read", "fail_lock"])
def test_prewrite_failure(flag):
    original = managed()
    setattr(adapter.get_state("r1"), flag, True)
    tx = submit(body())
    assert tx["status"] == "FAILED_NO_CHANGE" and tx["snapshot_id"] is None
    assert all(o["status"] == "PENDING" for o in tx["operations"])
    setattr(adapter.get_state("r1"), flag, False)
    assert managed() == original


@pytest.mark.parametrize("flag", ["fail_restore", "verify_result_override"])
def test_unresolved(flag):
    setattr(adapter.get_state("r1"), flag, flag == "fail_restore")
    tx = submit(body(False))
    assert tx["status"] == "UNRESOLVED" and tx["rollback_verified"] is False


def test_invalid_order_unknown_device_and_missing_snapshot():
    client = TestClient(app)
    payload = body(); payload["operations"].reverse()
    assert client.post("/api/change-requests", json=payload).status_code == 422
    payload = body(); payload["device_id"] = "r9"
    assert client.post("/api/change-requests", json=payload).status_code == 404
    assert client.get("/api/snapshots/missing").status_code == 404
    assert client.get("/api/change-requests/missing").status_code == 404


def test_cleanup_failure_does_not_falsely_claim_rollback():
    adapter.get_state("r1").fail_unlock = True
    tx = submit(body())
    assert tx["status"] == "SUCCESS" and "unlock" in tx["error"].lower()
    assert tx["rollback_verified"] is None
