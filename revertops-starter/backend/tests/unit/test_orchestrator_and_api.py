"""Consolidation regression tests for the canonical API and incident delivery."""
import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.database import Base, SessionLocal, engine
from app.main import adapter, app, seed_devices
from app.models import AuditEvent, NotificationLog, Transaction
from app.services.adapter import FakeDeviceState
from app.services.change_api import build_change_router

@pytest.fixture(autouse=True)
def reset_state():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    adapter._states = {f"r{i}": FakeDeviceState(device_id=f"r{i}") for i in (1, 2, 3)}

def payload(enabled=True):
    return {"device_id": "r1", "actor": "verald", "reason": "Consolidation regression",
        "operations": [
            {"type": "set_description", "interface": "eth1", "description": "Core link"},
            {"type": "set_loopback", "interface": "Loopback100", "ipv4": "10.20.30.1", "prefix_length": 32},
            {"type": "set_enabled", "interface": "eth2", "enabled": enabled},
        ]}

def test_only_canonical_transaction_routes():
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    expected = {"/api/health", "/api/devices", "/api/devices/{device_id}/status",
        "/api/devices/{device_id}/config", "/api/devices/{device_id}/snapshots",
        "/api/snapshots/{snapshot_id}", "/api/change-requests",
        "/api/change-requests/{transaction_id}", "/api/audit-logs"}
    assert expected <= set(paths)
    assert sum(len(paths[p]) for p in expected) == 11
    assert not any(p in paths for p in ("/api/" + "changes", "/api/" + "transactions",
        "/api/" + "transactions/{transaction_id}", "/api/" + "audit-events"))
    client = TestClient(app)
    assert client.post("/api/" + "changes", json=payload(False)).status_code == 404
    assert client.get("/api/" + "transactions").status_code == 404
    assert client.get("/api/" + "audit-events").status_code == 404

@pytest.mark.parametrize("scenario,expected,delivery_status", [
    ("success", "SUCCESS", "DISABLED"),
    ("policy", "ROLLED_BACK", "SENT"),
    ("notifier_failure", "ROLLED_BACK", "FAILED"),
    ("unresolved", "UNRESOLVED", "SENT"),
    ("prewrite", "FAILED_NO_CHANGE", "SENT"),
])
def test_canonical_incident_delivery(scenario, expected, delivery_status):
    calls = []
    persisted = []
    if scenario == "unresolved":
        adapter.get_state("r1").fail_restore = True
    if scenario == "prewrite":
        adapter.get_state("r1").fail_lock = True
    def notifier(tx):
        calls.append(tx.id)
        # The outcome and pending delivery must already be committed.
        with SessionLocal() as db:
            persisted.append((db.get(Transaction, tx.id).status,
                db.get(Transaction, tx.id).notification_status,
                db.query(NotificationLog).filter_by(transaction_id=tx.id).one().status))
        if scenario == "notifier_failure":
            raise RuntimeError("private-token-should-not-be-recorded")
    test_app = FastAPI()
    test_app.include_router(build_change_router(adapter, seed_devices, notifier=notifier))
    client = TestClient(test_app)
    response = client.post("/api/change-requests", json=payload(scenario in {"success", "prewrite"}))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == expected
    assert body["notification_status"] == delivery_status
    assert len(calls) == (0 if scenario == "success" else 1)
    assert persisted == ([] if scenario == "success" else [(expected, "PENDING", "PENDING")])
    assert body["rollback_verified"] is (True if expected == "ROLLED_BACK" else False if expected == "UNRESOLVED" else None)
    with SessionLocal() as db:
        logs = db.query(NotificationLog).filter_by(transaction_id=body["id"]).all()
        if scenario == "success":
            assert not logs
        else:
            assert len(logs) == 1 and logs[0].status == delivery_status
            assert "private-token" not in logs[0].detail
            assert db.query(AuditEvent).filter_by(transaction_id=body["id"], event="NOTIFICATION_" + delivery_status).count() == 1
    assert client.get("/api/change-requests/" + body["id"]).json() == body


def test_historical_transaction_read_compatibility():
    with SessionLocal() as db:
        seed_devices(db)
        tx = Transaction(id="old-record", device_id="r1", actor="legacy", reason="old test",
            status="SUCCESS", operations_json=json.dumps(payload(False)["operations"]), notification_status="DISABLED")
        db.add(tx)
        for i in (1, 2, 3):
            db.add(AuditEvent(id=f"old-event-{i}", transaction_id="old-record", device_id="r1",
                event="operation.applied", details=json.dumps({"step": i})))
        db.commit()
    client = TestClient(app)
    response = client.get("/api/change-requests/old-record")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "SUCCESS"
    assert "not revalidated" in result["error"]
    assert [x["status"] for x in result["operations"]] == ["APPLIED"] * 3
    assert client.get("/api/change-requests").status_code == 200
    with SessionLocal() as db:
        assert json.loads(db.get(Transaction, "old-record").operations_json)[2]["enabled"] is False
