import { useEffect, useRef, useState } from 'react'
import { getDevices, submitChangeRequest, describeError } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import TransactionResult from '../components/TransactionResult'

const IPV4 = /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/

const EMPTY = {
  device_id: '',
  actor: '',
  reason: '',
  description: '',
  ipv4: '10.255.0.1',
  prefix_length: '32',
  eth2_enabled: true,
}

function validate(f) {
  const errors = {}
  if (!f.device_id) errors.device_id = 'Choose a device.'
  if (!f.actor.trim()) errors.actor = 'Required.'
  if (!f.reason.trim()) errors.reason = 'Required.'
  if (!f.description.trim()) errors.description = 'Required.'
  if (!IPV4.test(f.ipv4.trim())) errors.ipv4 = 'Enter a valid IPv4 address, e.g. 10.255.0.1'
  const p = Number(f.prefix_length)
  if (!Number.isInteger(p) || p < 1 || p > 32) errors.prefix_length = 'Whole number from 1 to 32.'
  return errors
}

// Exactly 3 operations, in contract order
function buildBody(f) {
  return {
    device_id: f.device_id,
    actor: f.actor.trim(),
    reason: f.reason.trim(),
    operations: [
      { type: 'set_description', interface: 'eth1', description: f.description.trim() },
      { type: 'set_loopback', interface: 'Loopback100', ipv4: f.ipv4.trim(), prefix_length: Number(f.prefix_length) },
      { type: 'set_enabled', interface: 'eth2', enabled: f.eth2_enabled },
    ],
  }
}

function Field({ label, error, hint, children }) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-slate-700">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && !error && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  )
}

const input = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none disabled:bg-slate-100'

export default function ChangeRequest({ mock }) {
  const devices = usePolling(getDevices, 0, [mock]) // load once; no need to poll here
  const [form, setForm] = useState(EMPTY)
  const [touched, setTouched] = useState(false)
  const [pending, setPending] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [result, setResult] = useState(null)
  const [submitError, setSubmitError] = useState(null)
  const timer = useRef(null)

  useEffect(() => () => clearInterval(timer.current), [])

  const errors = validate(form)
  const set = (key) => (e) => setForm(f => ({ ...f, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  async function onSubmit(e) {
    e.preventDefault()
    setTouched(true)
    if (Object.keys(errors).length || pending) return
    setPending(true); setResult(null); setSubmitError(null); setElapsed(0)
    timer.current = setInterval(() => setElapsed(s => s + 1), 1000)
    try {
      setResult(await submitChangeRequest(buildBody(form)))
    } catch (err) {
      setSubmitError(err)
    } finally {
      clearInterval(timer.current)
      setPending(false)
    }
  }

  const show = (k) => (touched ? errors[k] : undefined)

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
      <form onSubmit={onSubmit} noValidate className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h2 className="text-lg font-semibold">New change request</h2>
          <p className="text-sm text-slate-500">
            A backup is taken first. If any of the 3 changes fails, the device is rolled back automatically.
          </p>
        </div>

        <fieldset disabled={pending} className="space-y-4">
          <Field label="Device" error={show('device_id') || (devices.error && describeError(devices.error))}>
            <select className={input} value={form.device_id} onChange={set('device_id')}>
              <option value="">{devices.loading ? 'Loading devices…' : 'Select a device'}</option>
              {devices.data?.map(d => (
                <option key={d.id} value={d.id}>{d.name} ({d.host}:{d.port})</option>
              ))}
            </select>
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Operator" error={show('actor')} hint="Your name or label (not a login)">
              <input className={input} value={form.actor} onChange={set('actor')} placeholder="lab-operator" />
            </Field>
            <Field label="Reason" error={show('reason')}>
              <input className={input} value={form.reason} onChange={set('reason')} placeholder="Maintenance test" />
            </Field>
          </div>

          <div className="rounded-lg border border-slate-200 p-4">
            <p className="text-xs font-semibold tracking-wide text-slate-500">CHANGE 1 · eth1</p>
            <Field label="Interface description" error={show('description')}>
              <input className={input} value={form.description} onChange={set('description')} placeholder="New uplink" />
            </Field>
          </div>

          <div className="rounded-lg border border-slate-200 p-4">
            <p className="text-xs font-semibold tracking-wide text-slate-500">CHANGE 2 · Loopback100</p>
            <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
              <Field label="IPv4 address" error={show('ipv4')}>
                <input className={input} value={form.ipv4} onChange={set('ipv4')} />
              </Field>
              <Field label="Prefix length" error={show('prefix_length')}>
                <input className={input} type="number" min="1" max="32" value={form.prefix_length} onChange={set('prefix_length')} />
              </Field>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 p-4">
            <p className="text-xs font-semibold tracking-wide text-slate-500">CHANGE 3 · eth2</p>
            <label className="mt-1 flex items-center gap-2 text-sm font-medium text-slate-700">
              <input type="checkbox" checked={form.eth2_enabled} onChange={set('eth2_enabled')} />
              Interface enabled
            </label>
            {!form.eth2_enabled && (
              <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                Lab policy says eth2 must stay enabled. Disabling it is the planned failure test and should trigger a rollback.
              </p>
            )}
          </div>
        </fieldset>

        <button type="submit" disabled={pending}
          className="w-full rounded-lg bg-slate-900 px-4 py-2.5 font-medium text-white disabled:cursor-not-allowed disabled:opacity-50">
          {pending ? `Applying changes… ${elapsed}s` : 'Submit change request'}
        </button>
        {pending && <p className="text-center text-xs text-slate-500">This can take up to 2 minutes. Don't close the page.</p>}
      </form>

      <div className="space-y-4">
        {submitError && (
          <div className="rounded-xl border-2 border-red-300 bg-red-50 p-5 text-red-800">
            <p className="font-semibold">Request not completed</p>
            <p className="mt-1 text-sm">{describeError(submitError)}</p>
          </div>
        )}
        {result && <TransactionResult tx={result} />}
        {!result && !submitError && (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
            {pending ? 'Waiting for the result…' : 'The result will appear here after you submit.'}
          </div>
        )}
      </div>
    </div>
  )
}
