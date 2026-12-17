"""
RevertOps API.

Provides device inspection plus transaction execution, snapshot inspection,
and audit event querying over the NETCONF adapter and SQLite store.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, get_db
from app.models import AuditEvent, Device, Snapshot, Transaction   # database tables
from app.schemas import (                                          # request/response shapes
    AuditEventOut,
    ChangeRequestCreate,
    DeviceConfigOut,
    DeviceOut,
    DeviceStatusOut,
    OperationResultOut,
    OperationStepStatus,
    SnapshotDetailOut,
    SnapshotMetaOut,
    TransactionResultOut,
)
from app.services.adapter import AdapterError, FakeNetconfAdapter
from app.services.netconf_client import RealNetconfAdapter
from app.services.orchestrator import execute_change          # the transaction engine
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
    """Return the Webex notifier only when explicitly enabled via env var."""
    # Read WEBEX_NOTIFICATIONS_ENABLED (empty string if it isn't set).
    # .strip() removes stray spaces, .lower() makes "TRUE" and "True" work too.
    # The result is True only if the value is exactly "1", "true" or "yes";
    # anything else (unset, "0", "false", a typo) counts as off.
    enabled = os.getenv("WEBEX_NOTIFICATIONS_ENABLED", "").strip().lower() in {"1", "true", "yes"}

    # If enabled, return the function itself (not a call to it), so
    # execute_change can call it later with the transaction.
    # If not, return None, which execute_change treats as "no notifier"
    # and sets notification_status to DISABLED.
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


def _build_transaction_out(tx: Transaction, db: Session) -> TransactionResultOut:
    """Map a Transaction ORM row + its audit events into TransactionResultOut."""
    # The requested operations were saved as JSON text; turn them back into a list.
    # Only the COUNT matters here (one result row per operation).
    ops_raw = json.loads(tx.operations_json) if tx.operations_json else []

    # The database doesn't store a status per operation, so work it out from
    # the audit log:
    applied_steps: set[int] = set()   # step numbers that were applied
    failed_step: int | None = None    # the step that failed, if any

    for ev in tx.audit_events:
        if ev.event == "operation.applied":
            # details is JSON text like {"step": 2, "type": ..., "interface": ...}
            try:
                payload = json.loads(ev.details)
                if "step" in payload:
                    applied_steps.add(int(payload["step"]))
            except (ValueError, TypeError):
                pass  # ignore a malformed details value instead of crashing
        elif ev.event == "operation.failed" and failed_step is None:
            # First unapplied step (1-based) that failed, if any
            # The step that failed is the first one that was never applied
            for idx in range(1, len(ops_raw) + 1):
                if idx not in applied_steps:
                    failed_step = idx
                    break

    # Build one result per operation:
    #   applied -> APPLIED, the failing step -> FAILED, the rest -> PENDING
    # (steps after a failure never ran, so they stay PENDING)
    op_results: list[OperationResultOut] = []
    for idx in range(1, len(ops_raw) + 1):
        if idx in applied_steps:
            step_status: OperationStepStatus = "APPLIED"
        elif failed_step == idx:
            step_status = "FAILED"
        else:
            step_status = "PENDING"
        op_results.append(OperationResultOut(index=idx, status=step_status))

    return TransactionResultOut(
        id=tx.id,
        device_id=tx.device_id,
        actor=tx.actor,
        reason=tx.reason,
        # The database column is a plain string; the "type: ignore" silences the
        # type checker, which can't tell it's one of the allowed Literal values
        status=tx.status,  # type: ignore[arg-type]
        snapshot_id=tx.snapshot_id,
        created_at=tx.created_at,
        operations=op_results,
        rollback_verified=tx.rollback_verified,
        error=tx.error,
        notification_status=tx.notification_status,  # type: ignore[arg-type]
    )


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


# ---------------------------------------------------------------------------
# CHANGE / TRANSACTION ENDPOINTS
# ---------------------------------------------------------------------------

@app.post("/api/changes", response_model=TransactionResultOut, status_code=201)
def create_change(
    payload: ChangeRequestCreate,   # FastAPI validates the JSON body against this schema
    db: Session = Depends(get_db),  # (invalid input gets a 422 before this function runs)
) -> TransactionResultOut:
    """Execute a change transaction with pre-change snapshot and auto-rollback."""
    seed_devices(db)
    try:
        # Does the whole lock -> snapshot -> apply -> verify -> rollback flow.
        # Notifications are on only if enabled in the environment.
        tx = execute_change(db, adapter, payload, notifier=_get_notifier())
    except ValueError as exc:
        # execute_change raises ValueError for an unknown device_id
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    # 201 Created is returned even when the change failed or rolled back: the
    # request was processed, and the outcome is described in the body's status.
    return _build_transaction_out(tx, db)


@app.get("/api/transactions", response_model=list[TransactionResultOut])
def list_transactions(
    device_id: str | None = None,   # optional query parameter: /api/transactions?device_id=r1
    db: Session = Depends(get_db),
) -> list[TransactionResultOut]:
    """List recorded transactions, optionally filtered by device_id."""
    # Newest first
    query = db.query(Transaction).order_by(Transaction.created_at.desc())
    if device_id is not None:
        query = query.filter(Transaction.device_id == device_id)
    txs = query.all()
    return [_build_transaction_out(tx, db) for tx in txs]


@app.get("/api/transactions/{transaction_id}", response_model=TransactionResultOut)
def get_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
) -> TransactionResultOut:
    """Fetch a single transaction by ID."""
    tx = db.get(Transaction, transaction_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return _build_transaction_out(tx, db)


# ---------------------------------------------------------------------------
# SNAPSHOT ENDPOINTS
# ---------------------------------------------------------------------------

@app.get("/api/snapshots", response_model=list[SnapshotMetaOut])
def list_snapshots(
    device_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[SnapshotMetaOut]:
    """List pre-change snapshot metadata, optionally filtered by device_id."""
    # The list returns metadata only (id, time, checksum), not the XML,
    # which keeps responses small. Use the detail endpoint below for the XML.
    query = db.query(Snapshot).order_by(Snapshot.created_at.desc())
    if device_id is not None:
        query = query.filter(Snapshot.device_id == device_id)
    snaps = query.all()
    return [SnapshotMetaOut.model_validate(s) for s in snaps]


@app.get("/api/snapshots/{snapshot_id}", response_model=SnapshotDetailOut)
def get_snapshot(
    snapshot_id: str,
    db: Session = Depends(get_db),
) -> SnapshotDetailOut:
    """Fetch full details (including managed_xml) for a snapshot."""
    snap = db.get(Snapshot, snapshot_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return SnapshotDetailOut.model_validate(snap)


# ---------------------------------------------------------------------------
# AUDIT LOG ENDPOINT
# ---------------------------------------------------------------------------

@app.get("/api/audit-events", response_model=list[AuditEventOut])
def list_audit_events(
    transaction_id: str | None = None,   # both filters are optional and can be combined
    device_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[AuditEventOut]:
    """List audit events, optionally filtered by transaction_id and/or device_id."""
    # Oldest first, so the events read like a timeline
    query = db.query(AuditEvent).order_by(AuditEvent.created_at.asc())
    if transaction_id is not None:
        query = query.filter(AuditEvent.transaction_id == transaction_id)
    if device_id is not None:
        query = query.filter(AuditEvent.device_id == device_id)
    events = query.all()
    return [AuditEventOut.model_validate(e) for e in events]