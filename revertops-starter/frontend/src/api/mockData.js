// MOCK DATA — fake responses shaped like docs/API_CONTRACT.md.
// Examples only, NOT real test results from the lab. Times are relative to now
// so the "today" numbers on the Overview have something to show.

const now = Date.now()
const ago = (minutes) => new Date(now - minutes * 60000).toISOString()
const checksum = () => Math.random().toString(16).slice(2, 10)

export const mockDevices = [
  { id: 'r1', name: 'R1', host: '127.0.0.1', port: 8301, model: 'notconf', reachable: true },
  { id: 'r2', name: 'R2', host: '127.0.0.1', port: 8302, model: 'notconf', reachable: true },
  { id: 'r3', name: 'R3', host: '127.0.0.1', port: 8303, model: 'notconf', reachable: null },
]

export function mockConfigXml(deviceId) {
  return `<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <lab xmlns="urn:revertops:lab">
    <hostname>${deviceId.toUpperCase()}</hostname>
    <interface>
      <name>eth1</name>
      <description>Uplink</description>
      <enabled>true</enabled>
    </interface>
    <interface>
      <name>eth2</name>
      <description>Test interface</description>
      <enabled>true</enabled>
    </interface>
  </lab>
</data>`
}

const A = 'APPLIED'
const ops = (...s) => s.map((status, i) => ({ index: i + 1, status }))

// [id, device, actor, reason, status, notification, minutesAgo, operations, error]
const rows = [
  ['tx-0018', 'r1', 'jus', 'Uplink relabel and loopback', 'ROLLED_BACK', 'SENT', 6, ops(A, A, 'FAILED_VALIDATION'), 'eth2 must remain enabled'],
  ['tx-0017', 'r2', 'verald', 'Maintenance window prep', 'SUCCESS', 'DISABLED', 21, ops(A, A, A), null],
  ['tx-0016', 'r3', 'julius', 'Loopback for monitoring', 'FAILED_NO_CHANGE', 'DISABLED', 38, ops('NOT_RUN', 'NOT_RUN', 'NOT_RUN'), 'Running datastore is locked by another session'],
  ['tx-0015', 'r1', 'sherwin', 'Policy test (negative case)', 'ROLLED_BACK', 'SENT', 70, ops(A, A, 'FAILED_VALIDATION'), 'eth2 must remain enabled'],
  ['tx-0014', 'r2', 'julius', 'Session drop test', 'UNRESOLVED', 'FAILED', 107, ops(A, 'FAILED', 'NOT_RUN'), 'NETCONF session closed after a write'],
  ['tx-0013', 'r3', 'jus', 'Description cleanup', 'SUCCESS', 'DISABLED', 148, ops(A, A, A), null],
  ['tx-0012', 'r1', 'verald', 'Baseline change', 'SUCCESS', 'DISABLED', 183, ops(A, A, A), null],
  ['tx-0011', 'r2', 'sherwin', 'Rollback rehearsal', 'ROLLED_BACK', 'SENT', 1500, ops(A, A, 'FAILED_VALIDATION'), 'eth2 must remain enabled'],
  ['tx-0010', 'r1', 'jus', 'Loopback trial', 'SUCCESS', 'DISABLED', 1560, ops(A, A, A), null],
  ['tx-0009', 'r3', 'julius', 'First lab change', 'SUCCESS', 'DISABLED', 2950, ops(A, A, A), null],
  ['tx-0008', 'r2', 'verald', 'Connectivity check', 'SUCCESS', 'DISABLED', 5800, ops(A, A, A), null],
]

export const mockTransactions = rows.map(([id, device_id, actor, reason, status, notification_status, mins, operations, error]) => ({
  id, device_id, actor, reason, status,
  snapshot_id: status === 'FAILED_NO_CHANGE' ? null : 'snap-' + id.slice(3),
  created_at: ago(mins),
  operations,
  rollback_verified: status === 'ROLLED_BACK',
  error,
  notification_status,
}))

export const mockSnapshots = mockTransactions
  .filter(t => t.snapshot_id)
  .map(t => ({ id: t.snapshot_id, device_id: t.device_id, created_at: t.created_at, checksum: checksum() }))

// Audit events derived from the transactions above, newest first
export const mockAuditLogs = []
export function auditFor(t) {
  const base = new Date(t.created_at).getTime()
  const at = (s) => new Date(base + s * 1000).toISOString()
  const ev = []
  const add = (s, event, details) => ev.push({ id: `ev-${t.id}-${ev.length}`, transaction_id: t.id, device_id: t.device_id, event, created_at: at(s), details })
  add(0, 'TRANSACTION_STARTED', t.reason)
  if (t.status === 'FAILED_NO_CHANGE') {
    add(1, 'LOCK_FAILED', t.error)
  } else {
    add(1, 'SNAPSHOT_CREATED', t.snapshot_id)
    t.operations.forEach((o, i) => {
      if (o.status === 'APPLIED') add(2 + i, 'OPERATION_APPLIED', `Operation ${o.index}`)
      if (o.status === 'FAILED_VALIDATION') add(2 + i, 'VALIDATION_FAILED', t.error)
      if (o.status === 'FAILED') add(2 + i, 'OPERATION_FAILED', t.error)
    })
    if (t.status === 'ROLLED_BACK') add(6, 'ROLLBACK_VERIFIED', `Managed state matches ${t.snapshot_id}`)
    if (t.status === 'UNRESOLVED') add(6, 'ROLLBACK_UNVERIFIED', 'Could not confirm the original state')
  }
  add(8, 'TRANSACTION_FINISHED', t.status)
  if (t.notification_status === 'SENT') add(9, 'NOTIFICATION_SENT', 'Webex incident delivered')
  if (t.notification_status === 'FAILED') add(9, 'NOTIFICATION_FAILED', 'Webex returned 401')
  return ev
}
mockTransactions.forEach(t => mockAuditLogs.push(...auditFor(t)))
mockAuditLogs.sort((a, b) => b.created_at.localeCompare(a.created_at))
