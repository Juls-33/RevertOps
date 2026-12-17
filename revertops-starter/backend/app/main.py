"""
RevertOps API (starter stage).

A FastAPI app that lets you:
  - list lab routers,
  - check whether a router is reachable,
  - read a router's current config.

It talks to the FAKE NETCONF adapter (in-memory pretend routers), and stores
device info in a database through SQLAlchemy.
"""

from datetime import datetime, timezone
import os
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, get_db
from app.models import Device                      # the Device database table
from app.schemas import DeviceConfigOut, DeviceOut, DeviceStatusOut  # response shapes
from app.services.adapter import AdapterError, FakeNetconfAdapter
from app.services.netconf_client import RealNetconfAdapter

# Create the web app. title/version show up in the auto-generated docs at /docs
app = FastAPI(title="RevertOps", version="0.1.0")

# One shared fake adapter for the whole app. It holds the state of the
# pretend routers r1, r2, r3 in memory.
adapter_mode = os.getenv(
    "REVERTOPS_ADAPTER_MODE", "fake"
).strip().lower()

if adapter_mode == "real":
    adapter = RealNetconfAdapter()
elif adapter_mode == "fake":
    adapter = FakeNetconfAdapter()
else:
    raise ValueError(
        f"Unsupported adapter mode: {adapter_mode}"
    )

print(f"[RevertOps] Adapter mode: {adapter_mode}")


def _utc_now() -> datetime:
    """Current time in UTC (timezone-aware, so there's no local-time confusion)."""
    return datetime.now(timezone.utc)


def seed_devices(db: Session) -> None:
    """Insert default lab routers (r1, r2, r3) if they aren't in the DB yet."""
    # Each router's host/port can be overridden with environment variables,
    # e.g. REVERTOPS_R1_HOST. If the variable isn't set, the default after the
    # comma is used (local machine, ports 8301-8303).
    defaults = [
        {
            "id": "r1",
            "name": "Router R1",
            "host": os.getenv("REVERTOPS_R1_HOST", "127.0.0.1"),
            "port": int(os.getenv("REVERTOPS_R1_PORT", "1830")),
            "model": "revertops-lab",
        },
        {
            "id": "r2",
            "name": "Router R2",
            "host": os.getenv("REVERTOPS_R2_HOST", "127.0.0.1"),
            "port": int(os.getenv("REVERTOPS_R2_PORT", "1831")),
            "model": "revertops-lab",
        },
        {
            "id": "r3",
            "name": "Router R3",
            "host": os.getenv("REVERTOPS_R3_HOST", "127.0.0.1"),
            "port": int(os.getenv("REVERTOPS_R3_PORT", "1832")),
            "model": "revertops-lab",
        },
    ]
    changed = False
    for item in defaults:
        # db.get(...) looks up by primary key; None means it isn't there yet
        if db.get(Device, item["id"]) is None:
            db.add(Device(**item))  # **item turns the dict into keyword arguments
            changed = True
    # Only commit if we actually added something
    if changed:
        db.commit()


@app.on_event("startup")
def on_startup() -> None:
    """Runs once when the app starts."""
    # Create the database tables if they don't exist yet
    Base.metadata.create_all(bind=engine)
    # Open a database session by hand (there's no request here, so no get_db),
    # add the default routers, then always close the session.
    db = SessionLocal()
    try:
        seed_devices(db)
    finally:
        db.close()


@app.get("/api/health")
def health():
    """Simple "is the server alive?" check."""
    return {"status": "ok", "stage": "starter"}


@app.get("/api/devices", response_model=list[DeviceOut])
def list_devices(db: Session = Depends(get_db)) -> list[DeviceOut]:
    """List all devices, sorted by id."""
    # Depends(get_db) gives each request its own database session
    # (and closes it afterwards).
    seed_devices(db)  # make sure the defaults exist, even if the DB was wiped
    devices = db.query(Device).order_by(Device.id).all()
    # model_validate converts each database row into the DeviceOut response shape
    return [DeviceOut.model_validate(d) for d in devices]


@app.get("/api/devices/{device_id}/status", response_model=DeviceStatusOut)
def get_device_status(device_id: str, db: Session = Depends(get_db)) -> DeviceStatusOut:
    """Check whether a device is reachable by trying to read its config."""
    seed_devices(db)
    device = db.get(Device, device_id)
    if device is None:
        # Unknown device id -> 404 Not Found
        raise HTTPException(status_code=404, detail="Device not found")

    checked_at = _utc_now()
    try:
        # Open a session and read the config. We don't need the XML itself
        # (the "_ =" throws it away); success alone proves the device answers.
        with adapter.session(device.id) as session:
            _ = session.read_running_xml()

        # Success: record that the device is reachable
        device.reachable = True
        device.last_checked_at = checked_at
        device.last_error = None
        db.commit()
        return DeviceStatusOut(
            id=device.id,
            reachable=True,
            checked_at=checked_at,
            error=None,
        )
    except AdapterError as exc:
        # Failure: record it and still return a normal 200 response that
        # says reachable=False (an unreachable device is a valid status, not
        # a server error).
        device.reachable = False
        device.last_checked_at = checked_at
        device.last_error = str(exc)
        db.commit()
        return DeviceStatusOut(
            id=device.id,
            reachable=False,
            checked_at=checked_at,
            error=str(exc),
        )


@app.get("/api/devices/{device_id}/config", response_model=DeviceConfigOut)
def get_device_config(device_id: str, db: Session = Depends(get_db)) -> DeviceConfigOut:
    """Return a device's current running config as XML."""
    seed_devices(db)
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    retrieved_at = _utc_now()
    try:
        with adapter.session(device.id) as session:
            xml_str = session.read_running_xml()

        # Success: update the device's status fields and return the XML
        device.reachable = True
        device.last_checked_at = retrieved_at
        device.last_error = None
        db.commit()
        return DeviceConfigOut(
            device_id=device.id,
            xml=xml_str,
            retrieved_at=retrieved_at,
        )
    except AdapterError as exc:
        # Failure: save the error, then return 502 Bad Gateway.
        # Unlike /status, the caller asked for data we can't give, so this
        # one IS an error response. 502 means "the upstream device failed".
        device.reachable = False
        device.last_checked_at = retrieved_at
        device.last_error = str(exc)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

from app.services.change_api import build_change_router

app.include_router(build_change_router(adapter, seed_devices))