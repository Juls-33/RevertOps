// API client: one function per endpoint in docs/API_CONTRACT.md.
// In MOCK mode it returns fake data; in LIVE mode it calls the backend via the Vite /api proxy.
import { mockDevices, mockConfigXml, mockSnapshots, mockTransactions, mockAuditLogs, auditFor } from './mockData'

const STORAGE_KEY = 'revertops-mock-mode'
let sessionMockPreference = null

// Live API is the default. Explicit environment/browser preferences can enable sample data.
export function isMockMode() {
  if (sessionMockPreference !== null) return sessionMockPreference
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved !== null) return saved === 'true'
  } catch { /* storage unavailable */ }
  return import.meta.env.VITE_USE_MOCK === 'true'
}

export function setMockMode(on) {
  sessionMockPreference = Boolean(on)
  try { localStorage.setItem(STORAGE_KEY, String(on)) } catch { /* ignore */ }
}

// Error with the HTTP status so screens can show the right message (404, 409, 422, 503...).
export class ApiError extends Error {
  constructor(status, message, outcomeUnknown = false) {
    super(message)
    this.status = status
    this.outcomeUnknown = outcomeUnknown
  }
}

export function describeError(err) {
  if (!(err instanceof ApiError)) return err?.message || 'Unexpected error'
  if (err.outcomeUnknown) return 'Request outcome is not confirmed. Check the relevant history and device state before retrying.'
  switch (err.status) {
    case 0: return err.message === 'Request timed out' ? 'Request timed out. Check backend/device availability.' : 'Cannot reach the backend. Is it running?'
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
  const mutation = method !== 'GET' && method !== 'HEAD'
  try {
    const res = await fetch('/api' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
    let data = null
    try { data = await res.json() } catch (e) {
      if (e.name === 'AbortError') throw e
      if (res.ok) throw new ApiError(res.status, 'Invalid API response', mutation)
    }
    if (!res.ok) {
      const detail = data?.detail
      const msg = Array.isArray(detail) ? detail.map(d => d.msg).join('; ') : detail || res.statusText
      // A timeout/proxy/server failure does not establish whether a write occurred.
      throw new ApiError(res.status, msg, mutation && (res.status >= 500 || res.status === 408))
    }
    if (data === null) throw new ApiError(res.status, 'Empty API response', mutation)
    return data
  } catch (e) {
    if (e instanceof ApiError) throw e
    throw new ApiError(0, e.name === 'AbortError' ? 'Request timed out' : 'Network error', mutation)
  } finally {
    clearTimeout(timer)
  }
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
  return isMockMode() ? mock({ status: 'ok', stage: 'mock', adapter_mode: 'mock' }, 100) : request('/health')
}

export function getDevices() {
  return isMockMode() ? mock(mockDevices) : request('/devices')
}

// Poll actual status for each device; inventory alone only contains cached reachability.
// Independent checks can run in parallel. A failed HTTP probe is unknown, not proof of unreachability.
export async function getDevicesWithStatus() {
  const devices = await getDevices()
  return Promise.all(devices.map(async device => {
    try {
      const status = await getDeviceStatus(device.id)
      return { ...device, reachable: status.reachable, checked_at: status.checked_at, status_error: status.error }
    } catch (error) {
      return { ...device, reachable: null, checked_at: null, status_error: describeError(error) }
    }
  }))
}

export function getDeviceStatus(id) {
  if (isMockMode()) {
    const d = mockDevices.find(x => x.id === id)
    if (!d) return mockNotFound(`device ${id}`)
    return mock({ id, reachable: d.reachable, checked_at: new Date().toISOString(), error: d.reachable === false ? 'Connection refused' : null })
  }
  return request(`/devices/${encodeURIComponent(id)}/status`, { timeoutMs: 60000 })
}

export function getDeviceConfig(id) {
  if (isMockMode()) return mock({ device_id: id, xml: mockConfigXml(id), retrieved_at: new Date().toISOString() }, 500)
  return request(`/devices/${encodeURIComponent(id)}/config`, { timeoutMs: 60000 })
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
export async function submitChangeRequest(body) {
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
  const tx = await request('/change-requests', { method: 'POST', body, timeoutMs: 120000 })
  if (!tx?.id || !['SUCCESS', 'ROLLED_BACK', 'FAILED_NO_CHANGE', 'UNRESOLVED'].includes(tx.status)) {
    throw new ApiError(200, 'Unrecognized transaction response', true)
  }
  return tx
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
