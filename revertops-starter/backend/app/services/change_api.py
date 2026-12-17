"""Snapshot and synchronous transaction endpoints for the isolated local lab.

One Uvicorn worker only: the in-process locks serialize writes per device.
The device snapshot is committed before the first edit. A provisional
UNRESOLVED record survives a process interruption; no blind retries are made.
"""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from lxml import etree
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditEvent, Device, NotificationLog, Snapshot, Transaction
from app.schemas import (AuditEventOut, ChangeRequestCreate, SnapshotDetailOut,
                         SnapshotMetaOut, TransactionResultOut)
from app.services.adapter import AdapterError, AdapterRpcError

log = logging.getLogger(__name__)
LAB = "urn:revertops:lab"
WRITABLE = "urn:ietf:params:netconf:capability:writable-running:1.0"
ORDER = [("set_description", "eth1"), ("set_loopback", "Loopback100"),
         ("set_enabled", "eth2")]


def _id(prefix):
    return f"{prefix}-{uuid4().hex}"


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _event(db, device_id, event, detail, tx_id=None, created_at=None):
    db.add(AuditEvent(id=_id("ev"), transaction_id=tx_id, device_id=device_id,
                      event=event, details=detail,
                      created_at=created_at or datetime.now(timezone.utc)))


def _snapshot_view(row, detail=False):
    data = dict(id=row.id, device_id=row.device_id, created_at=_utc(row.created_at),
                checksum=row.checksum)
    return SnapshotDetailOut(**data, managed_xml=row.managed_xml) if detail else SnapshotMetaOut(**data)


def _stored_operations(row):
    """Read canonical results or pre-consolidation request-only records without rewriting history."""
    raw = json.loads(row.operations_json or "[]")
    if all(isinstance(op, dict) and "index" in op and "status" in op for op in raw):
        return raw, False
    # Old orchestrator stored requested operations; derive only evidenced step results.
    steps = [dict(index=i, status="PENDING") for i in range(1, len(raw) + 1)]
    for ev in sorted(row.audit_events, key=lambda e: (e.created_at, e.id)):
        if ev.event == "operation.applied":
            try:
                i = int(json.loads(ev.details)["step"]) - 1
                if 0 <= i < len(steps):
                    steps[i]["status"] = "APPLIED"
            except (ValueError, TypeError, KeyError):
                pass
        elif ev.event == "operation.failed":
            step = next((s for s in steps if s["status"] == "PENDING"), None)
            if step is not None:
                step["status"] = "FAILED"
    return steps, True


def _transaction_view(row):
    steps, legacy = _stored_operations(row)
    status = row.status if row.status != "PENDING" else "UNRESOLVED"
    error = row.error
    if legacy or row.status == "PENDING":
        note = "Historical record from the retired transaction engine; not revalidated against current policy."
        error = f"{error}; {note}" if error else note
    return TransactionResultOut(id=row.id, device_id=row.device_id, actor=row.actor,
        reason=row.reason, status=status, snapshot_id=row.snapshot_id,
        created_at=_utc(row.created_at), operations=steps,
        rollback_verified=row.rollback_verified, error=error,
        notification_status=row.notification_status)


def _managed_snapshot(raw):
    """Extract only the managed subtree, supporting the existing fake fixture."""
    try:
        root = etree.fromstring(raw.encode(), parser=etree.XMLParser(
            resolve_entities=False, no_network=True, load_dtd=False))
        if root.getroottree().docinfo.doctype:
            raise ValueError("Unexpected DOCTYPE")
        tags = {f"{{{LAB}}}device", f"{{{LAB}}}managed-interfaces"}
        nodes = [node for node in root.iter() if node.tag in tags]
        if len(nodes) != 1:
            raise ValueError("Expected a single managed subtree")
        return etree.tostring(nodes[0], encoding="unicode", pretty_print=True)
    except (ValueError, etree.XMLSyntaxError, TypeError) as exc:
        raise AdapterRpcError("Cannot extract managed snapshot") from exc


def _capture(db, session, device_id, snapshot_id):
    raw = session.read_running_xml()
    managed = _managed_snapshot(raw)
    before = session.read_managed()
    if "eth1" not in before or "eth2" not in before:
        raise AdapterRpcError("Required lab interfaces missing; refusing to write")
    db.add(Snapshot(id=snapshot_id, device_id=device_id,
                    checksum=sha256(raw.encode()).hexdigest(),
                    running_xml=raw, managed_xml=managed))
    return raw, before


def _apply_expected(expected, op):
    name = op["interface"]
    if op["type"] == "set_loopback":
        expected.setdefault(name, dict(description=None, enabled=True,
                                      ipv4=None, prefix_length=None))
        expected[name].update(enabled=True, ipv4=op["ipv4"], prefix_length=op["prefix_length"])
    elif op["type"] == "set_description":
        expected[name]["description"] = op["description"]
    else:
        expected[name]["enabled"] = op["enabled"]


def build_change_router(adapter, seed_devices, notifier=None):
    router = APIRouter(prefix="/api")
    locks = {f"r{i}": Lock() for i in (1, 2, 3)}

    def require_device(db, device_id):
        seed_devices(db)
        if device_id not in locks or db.get(Device, device_id) is None:
            raise HTTPException(404, "Device not found")

    def acquire(device_id):
        lock = locks[device_id]
        if not lock.acquire(blocking=False):
            raise HTTPException(409, "Device is busy with another transaction")
        return lock

    @router.post("/devices/{device_id}/snapshots", response_model=SnapshotMetaOut)
    def create_snapshot(device_id: str, db: Session = Depends(get_db)):
        require_device(db, device_id)
        lock = acquire(device_id)
        sid = _id("snap")
        try:
            with adapter.session(device_id) as session:
                session.lock_running()
                try:
                    _capture(db, session, device_id, sid)
                finally:
                    session.unlock_running()
            _event(db, device_id, "SNAPSHOT_CREATED", sid)
            db.commit()
            return _snapshot_view(db.get(Snapshot, sid))
        except AdapterError as exc:
            db.rollback()
            raise HTTPException(503, "Snapshot unavailable: " + str(exc)) from exc
        finally:
            lock.release()

    @router.get("/devices/{device_id}/snapshots", response_model=list[SnapshotMetaOut])
    def snapshots(device_id: str, db: Session = Depends(get_db)):
        require_device(db, device_id)
        return [_snapshot_view(s) for s in db.query(Snapshot).filter_by(device_id=device_id)
                .order_by(Snapshot.created_at.desc(), Snapshot.id.desc()).all()]

    @router.get("/snapshots/{snapshot_id}", response_model=SnapshotDetailOut)
    def snapshot(snapshot_id: str, db: Session = Depends(get_db)):
        row = db.get(Snapshot, snapshot_id)
        if row is None:
            raise HTTPException(404, "Snapshot not found")
        return _snapshot_view(row, detail=True)

    @router.post("/change-requests", response_model=TransactionResultOut)
    def change(payload: ChangeRequestCreate, db: Session = Depends(get_db)):
        ops = [op.model_dump() for op in payload.operations]
        if [(op["type"], op["interface"]) for op in ops] != ORDER:
            raise HTTPException(422, "Required order: eth1 description, Loopback100, eth2 enabled")
        device_id = payload.device_id
        require_device(db, device_id)
        lock = acquire(device_id)
        tid, sid = _id("tx"), _id("snap")
        steps = [dict(index=i, status="PENDING") for i in (1, 2, 3)]
        events = []

        def record(event, detail):
            events.append((event, detail, datetime.now(timezone.utc)))

        status, error, verified = "FAILED_NO_CHANGE", None, None
        write_attempted = False
        saved = False
        try:
            # Durable marker before any writes, including a crash/kill case.
            db.add(Transaction(id=tid, device_id=device_id, actor=payload.actor,
                reason=payload.reason, status="UNRESOLVED", snapshot_id=None,
                operations_json=json.dumps(steps), rollback_verified=None,
                error="Transaction in progress or interrupted; reconcile before retry",
                notification_status="DISABLED"))
            _event(db, device_id, "TRANSACTION_STARTED", "Change request accepted", tid)
            db.commit()
            try:
                with adapter.session(device_id) as session:
                    if WRITABLE not in session.capabilities:
                        raise AdapterRpcError("Writable-running capability unavailable")
                    session.lock_running()
                    try:
                        raw, before = _capture(db, session, device_id, sid)
                        # Store the original snapshot and its linkage before first edit.
                        db.flush()
                        db.get(Transaction, tid).snapshot_id = sid
                        _event(db, device_id, "SNAPSHOT_CREATED", sid, tid)
                        db.commit()
                        saved = True
                        expected = deepcopy(before)
                        try:
                            for i, op in enumerate(ops):
                                write_attempted = True  # even a rejected RPC may have applied data
                                try:
                                    session.apply(op, step_index=i + 1)
                                    _apply_expected(expected, op)
                                    actual = session.read_managed()
                                except Exception:
                                    steps[i]["status"] = "FAILED"
                                    record("OPERATION_FAILED", f"Operation {i+1} failed")
                                    raise
                                if actual != expected:
                                    steps[i]["status"] = "FAILED_VALIDATION"
                                    raise AdapterRpcError(f"Operation {i+1} readback mismatch")
                                if i == 2 and actual["eth2"]["enabled"] is not True:
                                    steps[i]["status"] = "FAILED_VALIDATION"
                                    raise AdapterRpcError("eth2 must remain enabled")
                                steps[i]["status"] = "APPLIED"
                                record("OPERATION_APPLIED", f"Operation {i+1}")
                            status = "SUCCESS"
                        except Exception as exc:
                            error = str(exc) if isinstance(exc, AdapterError) else "Unexpected change execution error"
                            if not isinstance(exc, AdapterError):
                                log.exception("Unexpected transaction error")
                            record("CHANGE_FAILED", error)
                            try:
                                session.restore_managed(raw)
                                verified = session.verify(before)
                                status = "ROLLED_BACK" if verified else "UNRESOLVED"
                                if not verified:
                                    error += "; original managed state could not be verified"
                                record("ROLLBACK_VERIFIED" if verified else "ROLLBACK_UNVERIFIED",
                                       "Original managed state matched" if verified else "Original state did not match")
                            except Exception:
                                log.exception("Restoration failed")
                                status, verified = "UNRESOLVED", False
                                error += "; restoration or verification failed"
                                record("ROLLBACK_UNVERIFIED", "Restoration or verification failed")
                    finally:
                        # Release the datastore lock; never blindly retry configuration edits.
                        session.unlock_running()
            except AdapterError as exc:
                # Pre-write failure is safe. Cleanup errors after a verified outcome
                # are reported independently, without claiming rollback occurred.
                if not saved:
                    db.rollback()
                detail = str(exc)
                error = f"{error}; {detail}" if error else detail
                if not write_attempted:
                    status = "FAILED_NO_CHANGE"
                elif status not in ("SUCCESS", "ROLLED_BACK"):
                    status, verified = "UNRESOLVED", False
                record("SESSION_ERROR", detail)
            except Exception:
                db.rollback()
                log.exception("Unexpected transaction or snapshot failure")
                error = "Unexpected transaction or snapshot failure"
                status = "UNRESOLVED" if write_attempted else "FAILED_NO_CHANGE"
                verified = False if write_attempted else None
                record("TRANSACTION_ERROR", error)
            row = db.get(Transaction, tid)
            row.status, row.error, row.rollback_verified = status, error, verified
            row.operations_json = json.dumps(steps)
            for event, detail, created_at in events:
                _event(db, device_id, event, detail, tid, created_at)
            _event(db, device_id, "TRANSACTION_FINISHED", status, tid)
            db.commit()
            # Incident delivery is separate from the already durable configuration result.
            # Successful changes do not generate incident alerts.
            if notifier is not None and status in {"ROLLED_BACK", "UNRESOLVED", "FAILED_NO_CHANGE"}:
                row.notification_status = "PENDING"
                delivery = NotificationLog(id=_id("notification"), transaction_id=tid,
                                           status="PENDING", detail="Incident delivery pending")
                db.add(delivery)
                db.commit()
                try:
                    notifier(row)
                    row.notification_status = delivery.status = "SENT"
                    delivery.detail = "Incident notification delivered"
                except Exception:
                    row.notification_status = delivery.status = "FAILED"
                    # Do not persist raw HTTP errors, URLs, or authentication data.
                    delivery.detail = "Incident delivery failed; check Webex configuration or connectivity"
                _event(db, device_id, "NOTIFICATION_" + delivery.status, delivery.detail, tid)
                db.commit()
            return _transaction_view(row)
        finally:
            lock.release()

    @router.get("/change-requests", response_model=list[TransactionResultOut])
    def changes(db: Session = Depends(get_db)):
        return [_transaction_view(t) for t in db.query(Transaction)
                .order_by(Transaction.created_at.desc(), Transaction.id.desc()).all()]

    @router.get("/change-requests/{transaction_id}", response_model=TransactionResultOut)
    def transaction(transaction_id: str, db: Session = Depends(get_db)):
        row = db.get(Transaction, transaction_id)
        if row is None:
            raise HTTPException(404, "Transaction not found")
        return _transaction_view(row)

    @router.get("/audit-logs", response_model=list[AuditEventOut])
    def audit(db: Session = Depends(get_db)):
        rows = db.query(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).all()
        return [AuditEventOut(id=r.id, transaction_id=r.transaction_id, device_id=r.device_id,
                 event=r.event, created_at=_utc(r.created_at), details=r.details) for r in rows]

    return router
