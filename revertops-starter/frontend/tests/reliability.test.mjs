// API-client regression tests. Run with Node.js 22+: node --test tests/reliability.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const raw = readFileSync(new URL('../src/api/client.js', import.meta.url), 'utf8')
const source = raw.replace(/^import .* from ['"]\.\/mockData['"]$/m,
  'const mockDevices = [], mockSnapshots = [], mockTransactions = [], mockAuditLogs = []; const mockConfigXml = () => "", auditFor = () => [];')
  .replace('import.meta.env.VITE_USE_MOCK', 'undefined')
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: () => null } })
const api = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'))
const json = (value, status = 200) => new Response(JSON.stringify(value), { status })

test('fresh browser defaults to live API', () => {
  assert.equal(api.isMockMode(), false)
})

test('probes all devices and distinguishes unreachable from unknown', async () => {
  const calls = []
  globalThis.fetch = async path => {
    calls.push(path)
    if (path === '/api/devices') return json(['r1','r2','r3'].map(id => ({ id, reachable: true })))
    if (path.includes('/r1/')) return json({ reachable: true, checked_at: '2026-12-17T00:00:00Z', error: null })
    if (path.includes('/r2/')) return json({ reachable: false, checked_at: '2026-12-17T00:00:00Z', error: 'Connection failed' })
    throw new Error('network failure')
  }
  const result = await api.getDevicesWithStatus()
  assert.deepEqual(result.map(d => d.reachable), [true, false, null])
  assert.equal(result[1].status_error, 'Connection failed')
  assert.equal(result[2].checked_at, null)
  assert.deepEqual(calls.sort(), ['/api/devices','/api/devices/r1/status','/api/devices/r2/status','/api/devices/r3/status'].sort())
})

test('lost change response is uncertain, not safe to resubmit', async () => {
  globalThis.fetch = async () => { throw new DOMException('Aborted', 'AbortError') }
  await assert.rejects(api.submitChangeRequest({}), err => {
    assert.equal(err.outcomeUnknown, true)
    assert.match(api.describeError(err), /before retrying/)
    return true
  })
})

test('gateway failure on a change is uncertain', async () => {
  globalThis.fetch = async () => json({ detail: 'gateway timeout' }, 504)
  await assert.rejects(api.submitChangeRequest({}), err => err.status === 504 && err.outcomeUnknown)
})

test('rejected validation is a known failure', async () => {
  globalThis.fetch = async () => json({ detail: 'bad input' }, 422)
  await assert.rejects(api.submitChangeRequest({}), err => err.status === 422 && !err.outcomeUnknown)
})

test('invalid success response on a change is uncertain', async () => {
  globalThis.fetch = async () => new Response('not JSON', { status: 200 })
  await assert.rejects(api.submitChangeRequest({}), err => err.outcomeUnknown)
})


test('valid JSON with missing transaction outcome is uncertain', async () => {
  globalThis.fetch = async () => json({ unexpected: true })
  await assert.rejects(api.submitChangeRequest({}), err => err.outcomeUnknown)
})

test('valid terminal outcome is returned intact', async () => {
  const tx = { id: 'tx-123', status: 'ROLLED_BACK', rollback_verified: true }
  globalThis.fetch = async () => json(tx)
  assert.deepEqual(await api.submitChangeRequest({}), tx)
})
