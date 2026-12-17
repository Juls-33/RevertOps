// API client: one function per endpoint in docs/API_CONTRACT.md.
// In MOCK mode it returns fake data; in LIVE mode it calls the backend via the Vite /api proxy.
import { mockDevices, mockConfigXml, mockSnapshots, mockTransactions, mockAuditLogs, auditFor } from './mockData'

const STORAGE_KEY = 'revertops-mock-mode'

// Mock is ON by default unless VITE_USE_MOCK=false. The header toggle can override it.
export function isMockMode() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved !== null) return saved === 'true'
  } catch { /* storage unavailable */ }
  return import.meta.env.VITE_USE_MOCK !== 'false'
}

export function setMockMode(on) {
  try { localStorage.setItem(STORAGE_KEY, String(on)) } catch { /* ignore */ }
}

// Error with the HTTP status so screens can show the right message (404, 409, 422, 503...).
export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

export function describeError(err) {
  if (!(err instanceof ApiError)) return err?.message || 'Unexpected error'
  switch (err.status) {
    case 0: return 'Cannot reach the backend. Is it running?'
    case 404: return 'Not found: ' + err.message
    case 409: return 'Device is busy with another change. Try again shortly.'
    case 422: return 'Invalid input: ' + err.message
    case 503: return 'Device unavailable: ' + err.message
    case 500:
    case 502:
    case 504: return `Backend error (${err.status}). Is the backend running?`
    default: return `Error ${err.status}: ${err.message}`
  }
}

async function request(path, { method = 'GET', body, timeoutMs = 15000 } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  let res
  try {
    res = await fetch('/api' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
  } catch (e) {
    throw new ApiError(0, e.name === 'AbortError' ? 'Request timed out' : 'Network error')
  } finally {
    clearTimeout(timer)
  }
  let data = null
  try { data = await res.json() } catch { /* empty or non-JSON body */ }
  if (!res.ok) {
    // FastAPI puts messages in "detail" (a string, or a list for 422 validation errors)
    const detail = data?.detail
    const msg = Array.isArray(detail) ? detail.map(d => d.msg).join('; ') : detail || res.statusText
    throw new ApiError(res.status, msg)
  }
  return data
}

// Fake network delay so loading states are visible in mock mode
const delay = (ms) => new Promise(r => setTimeout(r, ms))
async function mock(value, ms = 300) {
  await delay(ms)
  return structuredClone(value)
}

function mockNotFound(what) {
  return delay(200).then(() => { throw new ApiError(404, what) })
}

// ---------- Endpoints ----------

export function getHealth() {
  return isMockMode() ? mock({ status: 'ok', stage: 'mock' }, 100) : request('/health')
}

export function getDevices() {
  return isMockMode() ? mock(mockDevices) : request('/devices')
}

export function getDeviceStatus(id) {
  if (isMockMode()) {
    const d = mockDevices.find(x => x.id === id)
    if (!d) return mockNotFound(`device ${id}`)
    return mock({ id, reachable: d.reachable, checked_at: new Date().toISOString(), error: d.reachable === false ? 'Connection refused' : null })
  }
  return request(`/devices/${encodeURIComponent(id)}/status`)
}

export function getDeviceConfig(id) {
  if (isMockMode()) return mock({ device_id: id, xml: mockConfigXml(id), retrieved_at: new Date().toISOString() }, 500)
  return request(`/devices/${encodeURIComponent(id)}/config`)
}

export function createSnapshot(id) {
  if (isMockMode()) {
    const snap = { id: 'snap-' + Date.now(), device_id: id, created_at: new Date().toISOString(), checksum: Math.random().toString(16).slice(2, 10) }
    mockSnapshots.unshift(snap)
    return mock(snap, 600)
  }
  return request(`/devices/${encodeURIComponent(id)}/snapshots`, { method: 'POST', timeoutMs: 60000 })
}

export function getDeviceSnapshots(id) {
  if (isMockMode()) return mock(mockSnapshots.filter(s => s.device_id === id))
  return request(`/devices/${encodeURIComponent(id)}/snapshots`)
}

export function getSnapshot(snapshotId) {
  if (isMockMode()) {
    const s = mockSnapshots.find(x => x.id === snapshotId)
    if (!s) return mockNotFound(`snapshot ${snapshotId}`)
    return mock({ ...s, xml: mockConfigXml(s.device_id) })
  }
  return request(`/snapshots/${encodeURIComponent(snapshotId)}`)
}

// Synchronous on the backend: can take a while, so allow up to 120 s.
export function submitChangeRequest(body) {
  if (isMockMode()) {
    // Mirrors the planned lab policy: eth2 must stay enabled, otherwise rollback.
    const fail = body.operations?.[2]?.enabled === false
    const n = String(mockTransactions.length + 8).padStart(4, '0')
    const tx = {
      id: 'tx-' + n, device_id: body.device_id, actor: body.actor, reason: body.reason,
      status: fail ? 'ROLLED_BACK' : 'SUCCESS', snapshot_id: 'snap-' + n,
      created_at: new Date().toISOString(),
      operations: [
        { index: 1, status: 'APPLIED' },
        { index: 2, status: 'APPLIED' },
        { index: 3, status: fail ? 'FAILED_VALIDATION' : 'APPLIED' },
      ],
      rollback_verified: fail, error: fail ? 'eth2 must remain enabled' : null,
      notification_status: fail ? 'SENT' : 'DISABLED',
    }
    mockTransactions.unshift(tx)
    mockSnapshots.unshift({ id: tx.snapshot_id, device_id: tx.device_id, created_at: tx.created_at, checksum: Math.random().toString(16).slice(2, 10) })
    mockAuditLogs.unshift(...auditFor(tx).reverse())
    return mock(tx, 2000)
  }
  return request('/change-requests', { method: 'POST', body, timeoutMs: 120000 })
}

export function getChangeRequests() {
  return isMockMode() ? mock(mockTransactions) : request('/change-requests')
}

export function getChangeRequest(txId) {
  if (isMockMode()) {
    const t = mockTransactions.find(x => x.id === txId)
    return t ? mock(t) : mockNotFound(`transaction ${txId}`)
  }
  return request(`/change-requests/${encodeURIComponent(txId)}`)
}

export function getAuditLogs() {
  return isMockMode() ? mock(mockAuditLogs) : request('/audit-logs')
}
