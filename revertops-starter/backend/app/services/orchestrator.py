"""
The transaction engine: runs one change request safely against a device.

The safe-change recipe it follows:
    lock -> snapshot (backup) -> apply operations -> verify
    if anything fails -> rollback from the snapshot -> verify the rollback
    always -> unlock, write audit events, send a notification

Every step is written to the audit log, so you can reconstruct what happened.
"""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from typing import Any

from lxml import etree
from sqlalchemy.orm import Session

from app.models import AuditEvent, Device, NotificationLog, Snapshot, Transaction
from app.schemas import ChangeRequestCreate
from app.services.adapter import AdapterError, FakeNetconfAdapter, LAB_NS, NSMAP


# ---------------------------------------------------------------------------
# SMALL HELPERS
# ---------------------------------------------------------------------------

def _sha256_text(content: str) -> str:
    """Fingerprint a string. Same text always gives the same checksum, so a
    changed or corrupted snapshot can be detected."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _managed_dict_to_xml(managed: dict[str, dict[str, Any]]) -> str:
    """Serialize managed interface state into deterministic XML under urn:revertops:lab."""
    # Root is <managed-interfaces> itself (unlike the adapter's read_running_xml,
    # which wraps it in <config>). This is the "managed subtree" stored in the snapshot.
    root = etree.Element("managed-interfaces", nsmap=NSMAP)

    # sorted() keeps interface order stable -> same state always gives the same XML
    for iface_name, cfg in sorted(managed.items()):
        iface_el = etree.SubElement(root, "interface")
        etree.SubElement(iface_el, "name").text = iface_name

        # Only write optional tags when they have a value
        if cfg.get("description") is not None:
            etree.SubElement(iface_el, "description").text = str(cfg["description"])

        # XML has no booleans, so use the strings "true"/"false"
        etree.SubElement(iface_el, "enabled").text = "true" if bool(cfg.get("enabled", True)) else "false"

        # The IP block needs BOTH address and prefix length
        if cfg.get("ipv4") is not None and cfg.get("prefix_length") is not None:
            ip_el = etree.SubElement(iface_el, "ipv4")
            etree.SubElement(ip_el, "address").text = str(cfg["ipv4"])
            etree.SubElement(ip_el, "prefix-length").text = str(cfg["prefix_length"])

    return etree.tostring(root, encoding="unicode", pretty_print=True)


def _apply_op_to_expected(expected: dict[str, dict[str, Any]], op: dict[str, Any]) -> None:
    """
    Apply an operation to our own in-memory COPY of the state.
    After all operations, this copy is "what the device SHOULD look like",
    and we compare it with what the device actually reports (verify).
    """
    op_type = op["type"]
    iface = op["interface"]
    if iface not in expected:
        raise AdapterError(f"Interface {iface} not found in expected managed state")

    if op_type == "set_description":
        expected[iface]["description"] = op["description"]
    elif op_type == "set_loopback":
        # str()/int() so the types match exactly what the device reports,
        # otherwise the comparison could fail on e.g. "32" vs 32
        expected[iface]["ipv4"] = str(op["ipv4"])
        expected[iface]["prefix_length"] = int(op["prefix_length"])
    elif op_type == "set_enabled":
        expected[iface]["enabled"] = bool(op["enabled"])
    else:
        raise AdapterError(f"Unsupported operation type: {op_type}")


def _record_audit(
    db: Session,
    *,  # everything after this must be passed by keyword (clearer call sites)
    transaction_id: str | None,
    device_id: str | None,
    event: str,
    details: dict[str, Any] | str,
) -> AuditEvent:
    """Add one audit-log row. It's only added to the session here; the caller's
    db.commit() saves it together with everything else."""
    # Details can be a ready-made string or a dict. Dicts are stored as JSON text;
    # default=str lets json handle things it can't serialize (like datetimes).
    payload = details if isinstance(details, str) else json.dumps(details, default=str)
    audit = AuditEvent(
        id=str(uuid.uuid4()),  # random unique id
        transaction_id=transaction_id,
        device_id=device_id,
        event=event,
        details=payload,
    )
    db.add(audit)
    return audit


def _record_notification(
    db: Session,
    *,
    transaction: Transaction,
    notifier: Any | None = None,
) -> None:
    """
    Send/record notification without ever altering the transaction's terminal status.
    If no notifier is configured, keeps notification_status='DISABLED'.
    """
    # No notifier given -> nothing to send
    if notifier is None:
        transaction.notification_status = "DISABLED"
        return

    try:
        # notifier is any function that takes the transaction (e.g. sends an email)
        notifier(transaction)
        transaction.notification_status = "SENT"
        db.add(
            NotificationLog(
                id=str(uuid.uuid4()),
                transaction_id=transaction.id,
                status="SENT",
                detail=f"Transaction {transaction.id} completed with status {transaction.status}",
            )
        )
    except Exception as exc:  # noqa: BLE001 — never fail a transaction due to notify error
        # Deliberately catches EVERYTHING: a broken email server must not turn a
        # successful change into a failed one. We just record the failure.
        transaction.notification_status = "FAILED"
        db.add(
            NotificationLog(
                id=str(uuid.uuid4()),
                transaction_id=transaction.id,
                status="FAILED",
                detail=str(exc),
            )
        )


# ---------------------------------------------------------------------------
# THE MAIN FUNCTION
# ---------------------------------------------------------------------------

def execute_change(
    db: Session,
    adapter: FakeNetconfAdapter,
    request: ChangeRequestCreate,
    *,
    notifier: Any | None = None,
) -> Transaction:
    """
    Execute a validated ChangeRequestCreate transaction:
    - FAILED_NO_CHANGE: lock or pre-change read fails before any mutation
    - SUCCESS: snapshot saved, all 3 operations applied, post-change verify() passes
    - ROLLED_BACK: apply or post-change verify fails, restore_managed() succeeds,
                  and post-rollback verify() passes
    - UNRESOLVED: rollback fails or post-rollback verify() fails
    """
    # --- Setup: make sure the device exists -------------------------------
    device = db.get(Device, request.device_id)
    if device is None:
        raise ValueError(f"Unknown device_id: {request.device_id}")

    # Convert the validated Pydantic operations into plain dicts
    # (mode="json" makes sure every value is JSON-friendly)
    ops_data = [op.model_dump(mode="json") for op in request.operations]

    # Create the transaction row (the "receipt" for this change), starting PENDING
    tx = Transaction(
        id=str(uuid.uuid4()),
        device_id=request.device_id,
        actor=request.actor.strip(),
        reason=request.reason.strip(),
        status="PENDING",
        snapshot_id=None,           # filled in once the snapshot exists
        operations_json=json.dumps(ops_data),
        rollback_verified=None,     # stays None unless a rollback happens
        error=None,
        notification_status="DISABLED",
    )
    db.add(tx)
    db.flush()  # send it to the DB now (no commit yet) so tx.id can be referenced

    _record_audit(
        db,
        transaction_id=tx.id,
        device_id=device.id,
        event="transaction.created",
        details={"actor": tx.actor, "reason": tx.reason, "operations_count": len(ops_data)},
    )

    # --- Variables tracked across the steps below -------------------------
    locked = False                       # did we get the lock? (decides if we unlock)
    snapshot_xml: str | None = None      # full backup XML, used for rollback
    before_managed: dict[str, dict[str, Any]] | None = None   # state before changes
    expected_managed: dict[str, dict[str, Any]] | None = None  # state we expect after
    mutation_attempted = False           # did we start changing the device?
    failure_error: str | None = None     # the first error, kept for the report

    # Open a connection to the device for the whole transaction
    with adapter.session(device.id) as session:
        # try/finally guarantees we unlock the device even if something goes wrong
        try:
            # ---- STEP 1: lock the running config -------------------------
            try:
                session.lock_running()
                locked = True
                _record_audit(
                    db,
                    transaction_id=tx.id,
                    device_id=device.id,
                    event="datastore.locked",
                    details={"device_id": device.id},
                )
            except AdapterError as exc:
                # Couldn't lock -> nothing was changed. Record it, finish early.
                tx.status = "FAILED_NO_CHANGE"
                tx.error = str(exc)
                _record_audit(
                    db,
                    transaction_id=tx.id,
                    device_id=device.id,
                    event="datastore.lock_failed",
                    details={"error": str(exc)},
                )
                _record_notification(db, transaction=tx, notifier=notifier)
                db.commit()
                db.refresh(tx)  # reload from DB so the returned object is up to date
                return tx

            # ---- STEP 2: take the pre-change snapshot (the backup) -------
            try:
                snapshot_xml = session.read_running_xml()   # full config, for restoring
                before_managed = session.read_managed()     # dict form, for comparing
                snap = Snapshot(
                    id=str(uuid.uuid4()),
                    device_id=device.id,
                    checksum=_sha256_text(snapshot_xml),
                    running_xml=snapshot_xml,
                    managed_xml=_managed_dict_to_xml(before_managed),
                )
                db.add(snap)
                db.flush()
                tx.snapshot_id = snap.id  # link the transaction to its backup
                _record_audit(
                    db,
                    transaction_id=tx.id,
                    device_id=device.id,
                    event="snapshot.captured",
                    details={"snapshot_id": snap.id, "checksum": snap.checksum},
                )
            except AdapterError as exc:
                # No backup means no safe way to change anything, so stop here.
                # (The lock is still released by the finally block below.)
                tx.status = "FAILED_NO_CHANGE"
                tx.error = str(exc)
                _record_audit(
                    db,
                    transaction_id=tx.id,
                    device_id=device.id,
                    event="snapshot.failed",
                    details={"error": str(exc)},
                )
                _record_notification(db, transaction=tx, notifier=notifier)
                db.commit()
                db.refresh(tx)
                return tx

            # ---- STEP 3: apply the operations, then verify ---------------
            # deepcopy so changing "expected" never changes "before_managed"
            # (we still need the untouched original for rollback verification)
            expected_managed = copy.deepcopy(before_managed)
            try:
                # Apply the operations one by one, numbering them from 1
                for idx, op in enumerate(ops_data, start=1):
                    mutation_attempted = True
                    session.apply(op, step_index=idx)        # change the real device
                    _apply_op_to_expected(expected_managed, op)  # and our expected copy
                    _record_audit(
                        db,
                        transaction_id=tx.id,
                        device_id=device.id,
                        event="operation.applied",
                        details={"step": idx, "type": op["type"], "interface": op["interface"]},
                    )

                # After all steps: does the device match what we expect?
                verified = session.verify(expected_managed)
                if not verified:
                    # Raising here sends us to the rollback code below
                    raise AdapterError("Post-change verification returned False")

                # Everything worked
                _record_audit(
                    db,
                    transaction_id=tx.id,
                    device_id=device.id,
                    event="transaction.verified",
                    details={"verified": True},
                )
                tx.status = "SUCCESS"
                tx.rollback_verified = None  # no rollback was needed
                tx.error = None

            except AdapterError as exc:
                # ---- STEP 4: something failed -> try to ROLL BACK --------
                failure_error = str(exc)
                _record_audit(
                    db,
                    transaction_id=tx.id,
                    device_id=device.id,
                    event="operation.failed",
                    details={"error": failure_error, "mutation_attempted": mutation_attempted},
                )

                # Attempt rollback from pre-change snapshot
                try:
                    # Sanity checks: these were set in step 2, so can't be None here
                    assert snapshot_xml is not None
                    assert before_managed is not None
                    session.restore_managed(snapshot_xml)         # put the backup back
                    rollback_ok = session.verify(before_managed)  # is it really back?
                    tx.rollback_verified = bool(rollback_ok)

                    if rollback_ok:
                        # Best failure outcome: change failed, device is back to normal
                        tx.status = "ROLLED_BACK"
                        tx.error = failure_error
                        _record_audit(
                            db,
                            transaction_id=tx.id,
                            device_id=device.id,
                            event="rollback.succeeded",
                            details={"rollback_verified": True, "original_error": failure_error},
                        )
                    else:
                        # Restore ran but the device doesn't match the backup:
                        # a human needs to check it
                        tx.status = "UNRESOLVED"
                        tx.error = f"{failure_error}; rollback verification failed"
                        _record_audit(
                            db,
                            transaction_id=tx.id,
                            device_id=device.id,
                            event="rollback.verification_failed",
                            details={"rollback_verified": False, "original_error": failure_error},
                        )
                except AdapterError as rb_exc:
                    # The rollback itself errored: worst case, device state is unknown
                    tx.rollback_verified = False
                    tx.status = "UNRESOLVED"
                    tx.error = f"{failure_error}; rollback failed: {rb_exc}"
                    _record_audit(
                        db,
                        transaction_id=tx.id,
                        device_id=device.id,
                        event="rollback.failed",
                        details={"error": str(rb_exc), "original_error": failure_error},
                    )

        finally:
            # ---- STEP 5: always unlock (only if we actually got the lock) ----
            # Runs on success, rollback, and early returns above.
            if locked:
                try:
                    session.unlock_running()
                    _record_audit(
                        db,
                        transaction_id=tx.id,
                        device_id=device.id,
                        event="datastore.unlocked",
                        details={"device_id": device.id},
                    )
                except AdapterError as ul_exc:
                    # Unlock failure is logged but doesn't change the outcome
                    _record_audit(
                        db,
                        transaction_id=tx.id,
                        device_id=device.id,
                        event="datastore.unlock_failed",
                        details={"error": str(ul_exc)},
                    )

    # ---- STEP 6: notify, save everything, return the result ----------------
    # Only reached by SUCCESS / ROLLED_BACK / UNRESOLVED. The two early-return
    # cases above did their own notify + commit.
    _record_notification(db, transaction=tx, notifier=notifier)
    db.commit()    # one commit saves the transaction, snapshot, audit events, notifications
    db.refresh(tx)
    return tx