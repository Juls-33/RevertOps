"""
Tests for the RevertOps API endpoints and the fake NETCONF adapter.

Unlike the schema tests, these exercise the real FastAPI app (through
TestClient) plus the database, so each test must start from a clean slate.
That's what the reset_state fixture below is for.
"""

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import adapter, app
from app.services.adapter import FakeDeviceState, FakeNetconfAdapter


@pytest.fixture(autouse=True)  # autouse=True -> runs before EVERY test automatically
def reset_state():
    """Give every test a clean database and fresh fake routers."""
    # Make sure the tables exist
    Base.metadata.create_all(bind=engine)

    # Empty every table. reversed(sorted_tables) deletes "child" tables before
    # the "parent" tables they depend on, so foreign keys don't block deletion.
    db = SessionLocal()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    finally:
        db.close()  # always release the database connection

    # Replace the app's shared fake adapter state with brand-new routers.
    # This undoes failure switches (like fail_read) set by an earlier test.
    adapter._states = {
        "r1": FakeDeviceState(device_id="r1"),
        "r2": FakeDeviceState(device_id="r2"),
        "r3": FakeDeviceState(device_id="r3"),
    }
    yield  # the test runs here; anything after yield would run as cleanup


def test_list_devices_seeds_r1_r2_r3():
    """The DB starts empty, but listing devices should create and return r1-r3."""
    client = TestClient(app)  # a fake HTTP client that calls the app directly
    resp = client.get("/api/devices")
    assert resp.status_code == 200
    ids = [d["id"] for d in resp.json()]
    assert ids == ["r1", "r2", "r3"]  # also checks they're sorted by id


def test_device_status_and_config_success():
    """Happy path: a healthy device reports reachable and returns its XML."""
    client = TestClient(app)

    # /status -> reachable, no error
    status_resp = client.get("/api/devices/r1/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["reachable"] is True
    assert status_resp.json()["error"] is None

    # /config -> the XML for the right device
    cfg_resp = client.get("/api/devices/r1/config")
    assert cfg_resp.status_code == 200
    body = cfg_resp.json()
    assert body["device_id"] == "r1"
    assert "urn:revertops:lab" in body["xml"]  # our XML namespace is present
    assert "Loopback100" in body["xml"]        # a default interface is present


def test_device_not_found_returns_404():
    """Asking about a device that doesn't exist gives 404 on both endpoints."""
    client = TestClient(app)
    assert client.get("/api/devices/unknown/status").status_code == 404
    assert client.get("/api/devices/unknown/config").status_code == 404


def test_device_config_read_failure_returns_502_and_status_false():
    """When a device's read fails, /status reports it; /config returns an error."""
    client = TestClient(app)
    # Flip the failure switch on the fake router r2
    adapter.get_state("r2").fail_read = True

    # /status stays a normal 200, but says reachable = False
    status_resp = client.get("/api/devices/r2/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["reachable"] is False

    # /config can't deliver the data, so it returns 502 Bad Gateway
    cfg_resp = client.get("/api/devices/r2/config")
    assert cfg_resp.status_code == 502


def test_fake_adapter_apply_restore_and_verify():
    """Full rollback cycle on the adapter alone (no API, no database)."""
    fake = FakeNetconfAdapter()  # a separate adapter, not the app's shared one
    with fake.session("r1") as session:
        # 1. Take a "snapshot": the XML form (for restoring) and the dict form (for comparing)
        before_xml = session.read_running_xml()
        before_managed = session.read_managed()
        # Nothing has changed yet, so verify should match
        assert session.verify(before_managed) is True

        # 2. Make a change: give Loopback100 an IP address
        session.apply(
            {"type": "set_loopback", "interface": "Loopback100", "ipv4": "192.0.2.1", "prefix_length": 32},
            step_index=1,
        )
        assert session.read_managed()["Loopback100"]["ipv4"] == "192.0.2.1"

        # 3. Roll back from the snapshot XML, then confirm we're back to the original
        session.restore_managed(before_xml)
        assert session.verify(before_managed) is True