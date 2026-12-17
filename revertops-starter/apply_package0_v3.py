"""Guarded RevertOps backend consolidation. Run in revertops-starter."""
from pathlib import Path
import argparse, hashlib, re, subprocess, sys

BASELINE = '615fe3edc1408e03640650d6ad2f98ee5935a5ca'
HASHES = {
 'backend/app/main.py':'6e01b189a3bfeff8e03dd2acf28c894d3c81faf7',
 'backend/app/services/change_api.py':'1452923a2431335fbb13a43dff6fc364fc76a992',
 'backend/app/services/orchestrator.py':'8014d1f707cfa745dd86d76c10ace1448753d713',
 'backend/app/services/webex.py':'ee905e6b271e121ac1652b880d4ba68e7fd7342a',
 'backend/tests/unit/test_orchestrator_and_api.py':'e926b13fa2321cda999390f1d1f1f4658c1e40f0',
 'backend/tests/unit/test_webex.py':'cb0440ba826948ceb5fe6352f1471f61e375f9df',
 'backend/tests/unit/test_change_api.py':'bd3e3bf24f3f2b53edbed6c29669a4887b534a50',
 'backend/tests/unit/test_devices_and_adapter.py':'4dcd92570703e4f306b41623c1275557ea196908',
 '.env.example':'1ef2f8cfd03e9c5f7c88dd75139efe2d97ca7b62',
 'docs/API_CONTRACT.md':'37e2b5e39edd431cc1d6a7f2aa0487063cb1401d',
}

def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError('Expected exactly one occurrence of: ' + old[:110])
    return s.replace(old, new, 1)

def blob_hash(b):
    return hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()

def load(path, expected):
    b = Path(path).read_bytes()
    b = b.replace(b'\r\n', b'\n')
    actual = blob_hash(b)
    if actual != expected:
        # Editors may add/remove one final newline. Accept only if reversing
        # that exact change recovers the reviewed Git blob hash.
        candidates = [b[:-1]] if b.endswith(b'\n') else [b + b'\n']
        match = next((c for c in candidates if blob_hash(c) == expected), None)
        if match is None:
            raise ValueError(f'Baseline mismatch: {path}. Expected {expected}, normalized local {actual}. Do not overwrite teammate changes.')
        print(f'Accepted final-newline-only difference: {path}')
        b = match
    return b.decode('utf-8')

CONFTST = '''"""Isolate the entire pytest process before application imports or DB access."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import pytest

if "app.database" in sys.modules or "app.main" in sys.modules:
    raise RuntimeError("Application imported before test isolation; aborting unsafe test run")

_temp = TemporaryDirectory(prefix="revertops-pytest-")
_db = Path(_temp.name, "test.db").resolve()
os.environ["REVERTOPS_DATABASE_URL"] = "sqlite:///" + _db.as_posix()
os.environ["REVERTOPS_ADAPTER_MODE"] = "fake"
os.environ["WEBEX_NOTIFICATIONS_ENABLED"] = "false"
os.environ["WEBEX_ENABLED"] = "false"

@pytest.fixture(scope="session", autouse=True)
def verify_isolated_test_environment():
    from app.database import engine
    from app.main import adapter
    from app.services.adapter import FakeNetconfAdapter
    if engine.url.get_backend_name() != "sqlite" or Path(engine.url.database).resolve() != _db:
        pytest.exit("Refusing to execute tests against a non-temporary database", returncode=1)
    if not isinstance(adapter, FakeNetconfAdapter):
        pytest.exit("Refusing to execute tests against a real NETCONF device", returncode=1)
    yield

def pytest_sessionfinish(session, exitstatus):
    module = sys.modules.get("app.database")
    if module is not None:
        module.engine.dispose()
    _temp.cleanup()
'''

LEGACY = '''def _stored_operations(row):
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
'''

NOTIFY = '''            # Incident delivery is separate from the already durable configuration result.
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
'''

NEW_TESTS = '''"""Consolidation regression tests for the canonical API and incident delivery."""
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
'''

def transform(files):
    out = {}
    p = 'backend/app/main.py'; s = files[p]
    s = replace(s, 'import json\n', '')
    s = replace(s, 'from app.models import AuditEvent, Device, Snapshot, Transaction   # database tables', 'from app.models import Device')
    s = re.sub(r'from app.schemas import \([\s\S]*?\n\)\n', 'from app.schemas import DeviceConfigOut, DeviceOut, DeviceStatusOut\n', s, count=1)
    s = replace(s, 'from app.services.orchestrator import execute_change          # the transaction engine\n', '')
    start = s.index('def _build_transaction_out('); end = s.index('# ---------------------------------------------------------------------------\n# HEALTH + DEVICE ENDPOINTS', start)
    s = s[:start] + s[end:]
    start = s.index('# ---------------------------------------------------------------------------\n# CHANGE / TRANSACTION ENDPOINTS'); end = s.index('app.include_router(build_change_router', start)
    s = s[:start] + s[end:]
    start = s.index('def _get_notifier():'); end = s.index('def _utc_now()', start)
    s = s[:start] + '''def _get_notifier():
    """Explicit opt-in; accept the old example flag as a compatibility alias."""
    flag = os.getenv("WEBEX_NOTIFICATIONS_ENABLED", os.getenv("WEBEX_ENABLED", "false"))
    enabled = flag.strip().lower() in {"1", "true", "yes"}
    return send_webex_notification if enabled else None


''' + s[end:]
    out[p] = s
    p = 'backend/app/services/change_api.py'; s = files[p]
    s = replace(s, 'from app.models import AuditEvent, Device, Snapshot, Transaction', 'from app.models import AuditEvent, Device, NotificationLog, Snapshot, Transaction')
    start=s.index('def _transaction_view('); end=s.index('\ndef _managed_snapshot', start)
    s=s[:start]+LEGACY+'\n'+s[end:]
    start=s.index('            if notifier is not None:'); end=s.index('            return _transaction_view(row)', start)
    s=s[:start]+NOTIFY+s[end:]
    out[p]=s
    p='backend/tests/unit/test_webex.py'; s=files[p]
    s=replace(s,'        "/api/changes",','        "/api/change-requests",')
    s=replace(s,'    assert resp.status_code == 201','    assert resp.status_code == 200')
    s=replace(s,'    assert resp.json()["status"] == "SUCCESS"','    assert resp.json()["status"] == "ROLLED_BACK"\n    assert resp.json()["rollback_verified"] is True')
    out[p]=s
    p='backend/app/services/webex.py'; s=files[p]
    s=replace(s,'Intended to be passed as `notifier=send_webex_notification` into `execute_change()`.','Intended for the canonical `build_change_router(..., notifier=send_webex_notification)`.')
    out[p]=s
    out['backend/tests/unit/test_orchestrator_and_api.py']=NEW_TESTS
    out['conftest.py']=CONFTST
    p='.env.example'; s=files[p]; s=replace(s,'WEBEX_ENABLED=false','WEBEX_NOTIFICATIONS_ENABLED=false\n# Optional incoming webhook URL (keep private):\nWEBEX_WEBHOOK_URL=')
    out[p]=s
    p='docs/API_CONTRACT.md'; s=files[p]
    s=replace(s,'# API contract (v0.1 proposal)','# API contract (canonical endpoints)')
    s=replace(s,'Only `/api/health` exists in the starter. All other endpoints are planned.','The endpoints below are implemented; `/api/health` is also available.')
    s=replace(s,'503 unavailable before start','502 configuration retrieval failure, 503 manual snapshot unavailable; accepted pre-write transaction failures return 200 / FAILED_NO_CHANGE')
    s += '\n## Incident notification policy\n\nEnable with `WEBEX_NOTIFICATIONS_ENABLED=true` (legacy `WEBEX_ENABLED` accepted only if the canonical flag is unset). Set `WEBEX_WEBHOOK_URL` or both `WEBEX_BOT_TOKEN` and `WEBEX_ROOM_ID` privately in the backend process environment. SUCCESS does not send an incident. ROLLED_BACK, UNRESOLVED and FAILED_NO_CHANGE are eligible. Persist the transaction outcome first, then PENDING and a delivery record before sending; persist SENT or FAILED separately. Do not retry automatically.\n'
    out[p]=s
    out['backend/app/services/orchestrator.py']=None
    for p,s in out.items():
        if s is not None and p.endswith('.py'): compile(s,p,'exec')
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--check',action='store_true'); args=parser.parse_args()
    try:
        files={p:load(p,h) for p,h in HASHES.items()}
        if Path('conftest.py').exists(): raise ValueError('Existing conftest.py: review instead of overwriting')
        out=transform(files)
        # Check all tracked text files for callers of retired endpoints or engine imports.
        root=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
        cwd=Path.cwd().resolve()
        listed=subprocess.check_output(['git','ls-files','-z'],cwd=root).decode().split('\0')
        skipped={str((cwd/p).resolve()) for p in out}
        stale=[]
        for name in listed:
            path=root/name
            if not path.is_file() or str(path.resolve()) in skipped or path.suffix.lower() not in {'.py','.js','.jsx','.ts','.tsx','.md','.json','.sh','.ps1','.yml','.yaml'}: continue
            try: s=path.read_text(encoding='utf-8')
            except (UnicodeError,OSError): continue
            if re.search(r'/api/(?:changes|transactions|audit-events)\b|(?:from|import)\s+app\.services\.orchestrator\b|\bexecute_change\s*\(',s):
                stale.append(str(path.relative_to(root)))
        if stale: raise ValueError('Remaining references to retired API/engine: '+', '.join(stale)+'; inspect before applying')
        print('Baseline and reference checks passed. Planned changes:')
        for p,s in out.items(): print(('DELETE ' if s is None else 'WRITE  ')+p)
        if args.check: return
        branch=subprocess.check_output(['git','branch','--show-current'],text=True).strip()
        if not branch or branch in {'main','master','develop'}: raise ValueError('Create a separate fix branch first')
        for p,s in out.items():
            path=Path(p)
            if s is None: path.unlink()
            else: path.write_bytes(s.encode('utf-8'))
        print('Package 0 applied. Run pytest and inspect git diff before pushing.')
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        print('STOP:',exc,file=sys.stderr); sys.exit(1)

if __name__=='__main__': main()
