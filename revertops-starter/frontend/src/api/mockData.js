// MOCK DATA — fake responses shaped exactly like docs/API_CONTRACT.md.
// These are examples only, NOT real test results from the lab.

export const mockDevices = [
  { id: 'r1', name: 'R1', host: '127.0.0.1', port: 8301, model: 'notconf', reachable: true },
  { id: 'r2', name: 'R2', host: '127.0.0.1', port: 8302, model: 'notconf', reachable: true },
  { id: 'r3', name: 'R3', host: '127.0.0.1', port: 8303, model: 'notconf', reachable: null },
]

export const mockConfigXml = `<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <lab xmlns="urn:revertops:lab">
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

export const mockSnapshots = [
  { id: 'snap-002', device_id: 'r1', created_at: '2026-12-15T06:10:00Z', checksum: 'b7e1c2d9' },
  { id: 'snap-001', device_id: 'r1', created_at: '2026-12-15T06:00:00Z', checksum: 'a3f9e0c4' },
]

export const mockTransactions = [
  {
    id: 'tx-002', device_id: 'r1', actor: 'lab-operator', reason: 'Successful change test',
    status: 'SUCCESS', snapshot_id: 'snap-002', created_at: '2026-12-15T06:10:00Z',
    operations: [
      { index: 1, status: 'APPLIED' },
      { index: 2, status: 'APPLIED' },
      { index: 3, status: 'APPLIED' },
    ],
    rollback_verified: false, error: null, notification_status: 'DISABLED',
  },
  {
    id: 'tx-001', device_id: 'r1', actor: 'lab-operator', reason: 'Maintenance test',
    status: 'ROLLED_BACK', snapshot_id: 'snap-001', created_at: '2026-12-15T06:00:00Z',
    operations: [
      { index: 1, status: 'APPLIED' },
      { index: 2, status: 'APPLIED' },
      { index: 3, status: 'FAILED_VALIDATION' },
    ],
    rollback_verified: true, error: 'eth2 must remain enabled', notification_status: 'SENT',
  },
]

export const mockAuditLogs = [
  { id: 'ev-004', transaction_id: 'tx-001', device_id: 'r1', event: 'ROLLBACK_VERIFIED', created_at: '2026-12-15T06:00:09Z', details: 'Managed state matches snapshot snap-001' },
  { id: 'ev-003', transaction_id: 'tx-001', device_id: 'r1', event: 'VALIDATION_FAILED', created_at: '2026-12-15T06:00:06Z', details: 'eth2 must remain enabled' },
  { id: 'ev-002', transaction_id: 'tx-001', device_id: 'r1', event: 'SNAPSHOT_CREATED', created_at: '2026-12-15T06:00:01Z', details: 'snap-001' },
  { id: 'ev-001', transaction_id: 'tx-001', device_id: 'r1', event: 'TRANSACTION_STARTED', created_at: '2026-12-15T06:00:00Z', details: 'Maintenance test' },
]
