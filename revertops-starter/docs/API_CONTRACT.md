# API contract (canonical endpoints)

Agree at kickoff; the lead owns revisions. The endpoints below are implemented; `/api/health` is also available. Vite proxies `/api` to localhost:8000. JSON; UTC ISO timestamps; IDs are strings; never return credentials. UI polls status/history every 5 seconds (avoid overlapping requests), and refetches after mutations. Disable submission while pending; no whole-page reload.

| Method | Path | Response / request |
|---|---|---|
| GET | /api/devices | array of `{id,name,host,port,model,reachable}` (reachable may be null until tested) |
| GET | /api/devices/{id}/status | `{id,reachable,checked_at,error}` |
| GET | /api/devices/{id}/config | `{device_id,xml,retrieved_at}`; redact secrets in UI |
| POST | /api/devices/{id}/snapshots | `{id,device_id,created_at,checksum}` |
| GET | /api/devices/{id}/snapshots | array of snapshot metadata |
| GET | /api/snapshots/{id} | metadata + managed XML (redacted if needed) |
| POST | /api/change-requests | see body and result below; synchronous MVP, client timeout ≥120s |
| GET | /api/change-requests | array of summaries |
| GET | /api/change-requests/{id} | transaction result |
| GET | /api/audit-logs | array of events newest first |

For MVP seed R1/R2/R3 in backend; optional registration later must only permit approved local endpoints. All mutation APIs must reject unknown targets and unsupported operation types.

```json
{
  "device_id":"r1", "actor":"lab-operator", "reason":"Maintenance test",
  "operations":[
    {"type":"set_description","interface":"eth1","description":"New uplink"},
    {"type":"set_loopback","interface":"Loopback100","ipv4":"10.255.0.1","prefix_length":32},
    {"type":"set_enabled","interface":"eth2","enabled":false}
  ]
}
```

Third change deliberately violates a lab post-change policy that eth2 must remain enabled; it is a valid configuration edit but an invalid maintenance outcome. `enabled:true` is the successful scenario. Only predefined eth1/eth2/Loopback100 are allowed. Use Pydantic discriminated union, reject unknown fields, exact 3 ordered operations. Require nonblank actor/reason; actor is a self-reported label, not authenticated identity. For NETCONF RPC rejection after partial edits, integration tests can call the adapter with a deliberately invalid typed leaf in a separate test harness, not arbitrary XML via HTTP.

Result example (HTTP 200 for a recorded transaction outcome; 422 invalid input, 404 unknown resource, 409 conflicting device transaction, 502 configuration retrieval failure, 503 manual snapshot unavailable; accepted pre-write transaction failures return 200 / FAILED_NO_CHANGE):

```json
{"id":"tx-001","device_id":"r1","actor":"lab-operator","reason":"Maintenance test","status":"ROLLED_BACK","snapshot_id":"snap-001","created_at":"2026-12-15T06:00:00Z","operations":[{"index":1,"status":"APPLIED"},{"index":2,"status":"APPLIED"},{"index":3,"status":"FAILED_VALIDATION"}],"rollback_verified":true,"error":"eth2 must remain enabled","notification_status":"SENT"}
```

Terminal transaction statuses: SUCCESS, ROLLED_BACK, FAILED_NO_CHANGE (only if no write occurred or unchanged verified), UNRESOLVED. Notification status: DISABLED, PENDING, SENT, FAILED. Keep separate. Audit event fields: `{id,transaction_id,device_id,event,created_at,details}`. Do not include secrets or full raw XML in logs/notifications.

## Adapter contract

`session(device)` context manager exposes `capabilities`, `lock_running()`, `unlock_running()`, `read_running_xml() -> str`, `read_managed() -> dict`, `apply(operation)`, `restore_managed(snapshot_xml)`, and `verify(expected_managed) -> bool`. Raise typed exceptions on RPC/transport failure. Snapshot must store original full running XML and parsed managed state before first write. XML must be constructed with lxml, namespace `urn:revertops:lab`, NETCONF config wrapper and explicit replace for managed subtree, not string concatenation or merge-only restore. Compare key-indexed interfaces, normalized boolean/IP values and missing nodes; compare ordered data appropriately. Restrict to writable-running capability unless team revises contract. Release device lock in finally and handle unlock failure separately. If session lost after a write, reconnect only if safe and re-establish lock; otherwise mark unresolved. No automatic blind retries. Serialize transactions per device in one backend process; do not use multiple Uvicorn workers.

Mock fixture and real adapter must implement same contract. UI sample responses are examples only, not observed test results.

## Incident notification policy

Enable with `WEBEX_NOTIFICATIONS_ENABLED=true` (legacy `WEBEX_ENABLED` accepted only if the canonical flag is unset). Set `WEBEX_WEBHOOK_URL` or both `WEBEX_BOT_TOKEN` and `WEBEX_ROOM_ID` privately in the backend process environment. SUCCESS does not send an incident. ROLLED_BACK, UNRESOLVED and FAILED_NO_CHANGE are eligible. Persist the transaction outcome first, then PENDING and a delivery record before sending; persist SENT or FAILED separately. Do not retry automatically.
