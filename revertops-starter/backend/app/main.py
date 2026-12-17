"""
RevertOps API.

Provides device inspection plus transaction execution, snapshot inspection,
and audit event querying over the NETCONF adapter and SQLite store.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, get_db
from app.models import Device
from app.schemas import DeviceConfigOut, DeviceOut, DeviceStatusOut
from app.services.adapter import AdapterError, FakeNetconfAdapter
from app.services.change_api import build_change_router
from app.services.netconf_client import RealNetconfAdapter
from app.services.webex import send_webex_notification

# Shared adapter holding device state for r1, r2, r3.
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


def _get_notifier():
    """Explicit opt-in; accept the old example flag as a compatibility alias."""
    flag = os.getenv("WEBEX_NOTIFICATIONS_ENABLED", os.getenv("WEBEX_ENABLED", "false"))
    enabled = flag.strip().lower() in {"1", "true", "yes"}
    return send_webex_notification if enabled else None


def _utc_now() -> datetime:
    """Current time in UTC (timezone-aware)."""
    return datetime.now(timezone.utc)


def seed_devices(db: Session) -> None:
    """Insert default lab routers (r1, r2, r3) if they aren't in the DB yet."""
    # Host/port can be overridden per router with environment variables
    # (e.g. REVERTOPS_R1_HOST); otherwise local defaults are used.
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
        # db.get looks up by primary key; None means the router isn't there yet
        if db.get(Device, item["id"]) is None:
            db.add(Device(**item))  # **item turns the dict into keyword arguments
            changed = True
    # Only commit if something was actually added
    if changed:
        db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables and default lab routers on startup."""
    # Code BEFORE the yield runs once at startup (this replaces the older
    # @app.on_event("startup")). The underscore on _app means "required by
    # FastAPI's signature, but unused here".
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_devices(db)
    finally:
        db.close()
    yield
    # Code AFTER the yield would run once at shutdown (nothing needed here)


# Create the app and attach the lifespan handler above
app = FastAPI(title="RevertOps", version="0.1.0", lifespan=lifespan)


# ---------------------------------------------------------------------------
# HEALTH + DEVICE ENDPOINTS
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    """Simple liveness check."""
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
    """Check whether a device is reachable by trying to read its running XML."""
    seed_devices(db)
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    checked_at = _utc_now()
    try:
        # Success of the read is the proof of reachability; the XML itself
        # isn't needed, so "_ =" throws it away.
        with adapter.session(device.id) as session:
            _ = session.read_running_xml()

        # Record the successful check on the device row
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
        # An unreachable device is a valid answer to "what's the status?", so
        # record it and still return a normal 200 with reachable=False.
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
        # Save the failure on the device row, then return 502 Bad Gateway.
        # Unlike /status, the caller asked for data we can't deliver, so this
        # IS an error response ("the upstream device failed").
        device.reachable = False
        device.last_checked_at = retrieved_at
        device.last_error = str(exc)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc


app.include_router(build_change_router(adapter, seed_devices, notifier=_get_notifier()))