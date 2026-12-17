import { useEffect, useRef, useState } from 'react'
import { getDevices, submitChangeRequest } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Field, Button, ErrorNote, inputClass } from './ui'

const IPV4 = /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/

function validate(f) {
  const e = {}
  if (!f.device_id) e.device_id = 'Choose a device.'
  if (!f.actor.trim()) e.actor = 'Required.'
  if (!f.reason.trim()) e.reason = 'Required.'
  if ([...f.actor.trim()].length > 120) e.actor = 'Maximum of 120 characters.'
  if ([...f.reason.trim()].length > 500) e.reason = 'Maximum of 500 characters.'
  if (!f.description.trim()) e.description = 'Required.'
  if (!IPV4.test(f.ipv4.trim())) e.ipv4 = 'Enter a valid IPv4 address.'
  const p = Number(f.prefix_length)
  if (!Number.isInteger(p) || p < 1 || p > 32) e.prefix_length = '1 to 32.'
  if ([...f.description.trim()].length > 128) e.description = 'Maximum of 128 characters.';
  return e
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

function Step({ n, title, children }) {
  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-card p-3">
      <p className="flex items-center gap-2 text-xs font-medium text-muted">
        <span className="font-mono text-subtle">{n}</span>{title}
      </p>
      {children}
    </div>
  )
}

export default function NewChangeForm({ mock, initialDevice, operator, onOperator, onDone, onReview, transactions }) {
  const devices = usePolling(getDevices, 0, [mock])
  const [f, setF] = useState({
    device_id: initialDevice || '', actor: operator || '', reason: '',
    description: '', ipv4: '10.255.0.1', prefix_length: '32', eth2_enabled: true,
  })
  const [touched, setTouched] = useState(false)
  const [pending, setPending] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState(null)
  const [uncertain, setUncertain] = useState(false)
  const timer = useRef(null)
  useEffect(() => () => clearInterval(timer.current), [])

  const latest = transactions?.find(t => t.device_id === f.device_id)
  const errors = validate(f)
  const show = (k) => (touched ? errors[k] : undefined)
  const set = (k) => (e) => setF(s => ({ ...s, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  async function submit(e) {
    e.preventDefault()
    setTouched(true)
    if (Object.keys(errors).length || pending || uncertain) return
    setPending(true); setError(null); setElapsed(0)
    timer.current = setInterval(() => setElapsed(s => s + 1), 1000)
    try {
      onOperator(f.actor.trim())
      const tx = await submitChangeRequest(buildBody(f))
      onDone(tx)
    } catch (err) {
      setError(err)
      if (err?.outcomeUnknown) setUncertain(true)
    } finally {
      clearInterval(timer.current)
      setPending(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-1 flex-col gap-4">
      <div>
        <h2 className="text-lg font-semibold text-fg">New change request</h2>
        <p className="text-[13px] leading-relaxed text-muted">A snapshot is taken before writes. If a change fails, recovery is attempted and verified; failed recovery is reported as unresolved.</p>
      </div>

      <fieldset disabled={pending || uncertain} className="flex flex-col gap-4">
        <Field label="Device" htmlFor="f-device" error={show('device_id')}>
          <select id="f-device" className={inputClass} value={f.device_id} onChange={set('device_id')}>
            <option value="">{devices.loading ? 'Loading…' : 'Select a device'}</option>
            {devices.data?.map(d => <option key={d.id} value={d.id}>{d.name} · {d.host}:{d.port}</option>)}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Operator" htmlFor="f-actor" error={show('actor')}>
            <input id="f-actor" className={inputClass} value={f.actor} onChange={set('actor')} placeholder="jus" />
          </Field>
          <Field label="Reason" htmlFor="f-reason" error={show('reason')}>
            <input id="f-reason" className={inputClass} value={f.reason} onChange={set('reason')} placeholder="Maintenance test" />
          </Field>
        </div>

        <Step n="1" title="eth1 description">
          <Field label="Description" htmlFor="f-desc" error={show('description')}>
            <input id="f-desc" className={inputClass} value={f.description} onChange={set('description')} placeholder="New uplink" />
          </Field>
        </Step>

        <Step n="2" title="Loopback100 IPv4">
          <div className="grid grid-cols-[1fr_72px] gap-3">
            <Field label="Address" htmlFor="f-ip" error={show('ipv4')}>
              <input id="f-ip" className={`${inputClass} font-mono`} value={f.ipv4} onChange={set('ipv4')} />
            </Field>
            <Field label="Prefix" htmlFor="f-prefix" error={show('prefix_length')}>
              <input id="f-prefix" type="number" min="1" max="32" className={`${inputClass} font-mono`} value={f.prefix_length} onChange={set('prefix_length')} />
            </Field>
          </div>
        </Step>

        <Step n="3" title="eth2 enabled state">
          <label className="flex cursor-pointer items-center justify-between gap-3 text-[13px] text-fg">
            Interface enabled
            <input type="checkbox" className="peer sr-only" checked={f.eth2_enabled} onChange={set('eth2_enabled')} />
            <span aria-hidden="true" className={`relative h-5 w-9 shrink-0 rounded-full transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${f.eth2_enabled ? 'bg-accent' : 'bg-line'}`}>
              <span className={`absolute top-0.5 size-4 rounded-full bg-white transition-all ${f.eth2_enabled ? 'left-[18px]' : 'left-0.5'}`} />
            </span>
          </label>
          {!f.eth2_enabled && (
            <p className="text-xs leading-relaxed text-warn">Lab policy requires eth2 to stay enabled. This is the planned failure test and should trigger a rollback.</p>
          )}
        </Step>
      </fieldset>

      {latest?.status === 'UNRESOLVED' && <p className="rounded-md border border-line bg-card p-2.5 text-xs text-warn">The most recent recorded transaction for this device is unresolved or still running. Check the transaction history and current configuration before submitting further changes.</p>}
      <ErrorNote error={error} />

      <div className="mt-auto flex flex-col gap-2">
        {uncertain && <Button type="button" onClick={onReview}>Review transaction history before retrying</Button>}
        <Button variant="primary" type="submit" disabled={pending || uncertain} className="h-9 w-full">
          {pending ? `Applying changes… ${elapsed}s` : 'Submit change request'}
        </Button>
        {pending && <p className="text-center text-xs text-subtle">The client waits up to 2 minutes. If the response is lost, the backend may still be processing.</p>}
      </div>
    </form>
  )
}
