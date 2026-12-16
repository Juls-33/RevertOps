import { useState } from 'react'
import {
  getDevices, getDeviceStatus, getDeviceConfig, createSnapshot, getDeviceSnapshots, describeError,
} from '../api/client'
import { usePolling } from '../hooks/usePolling'
import StatusBadge, { reachableStatus } from '../components/StatusBadge'
import XmlViewer from '../components/XmlViewer'

const fmt = (iso) => (iso ? new Date(iso).toLocaleString() : '—')

export default function Devices({ mock }) {
  const devices = usePolling(getDevices, 5000, [mock])
  const [selectedId, setSelectedId] = useState(null)
  const selected = devices.data?.find(d => d.id === selectedId) ?? devices.data?.[0]

  return (
    <div className="grid gap-4 md:grid-cols-[240px_1fr]">
      <section className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
        <h2 className="px-2 pb-2 text-sm font-medium text-slate-500">Devices</h2>
        {devices.loading && !devices.data && <p className="px-2 text-slate-500">Loading…</p>}
        {devices.error && <p className="px-2 text-red-600">{describeError(devices.error)}</p>}
        {devices.data?.length === 0 && <p className="px-2 text-slate-500">No devices.</p>}
        <ul className="space-y-1">
          {devices.data?.map(d => (
            <li key={d.id}>
              <button
                onClick={() => setSelectedId(d.id)}
                className={`flex w-full items-center justify-between rounded-lg px-2 py-2 text-left ${
                  selected?.id === d.id ? 'bg-slate-100' : 'hover:bg-slate-50'
                }`}
              >
                <span>
                  <span className="block font-medium">{d.name}</span>
                  <span className="block text-xs text-slate-500">{d.host}:{d.port}</span>
                </span>
                <StatusBadge status={reachableStatus(d.reachable)} />
              </button>
            </li>
          ))}
        </ul>
      </section>

      {selected ? <DeviceDetail key={selected.id + String(mock)} device={selected} mock={mock} /> : (
        !devices.loading && !devices.error && <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-slate-500">Select a device.</div>
      )}
    </div>
  )
}

function DeviceDetail({ device, mock }) {
  const status = usePolling(() => getDeviceStatus(device.id), 5000, [device.id, mock])
  const snapshots = usePolling(() => getDeviceSnapshots(device.id), 5000, [device.id, mock])

  const [config, setConfig] = useState(null)
  const [configError, setConfigError] = useState(null)
  const [configLoading, setConfigLoading] = useState(false)

  const [snapBusy, setSnapBusy] = useState(false)
  const [snapMsg, setSnapMsg] = useState(null)

  async function loadConfig() {
    setConfigLoading(true); setConfigError(null)
    try { setConfig(await getDeviceConfig(device.id)) }
    catch (e) { setConfig(null); setConfigError(e) }
    finally { setConfigLoading(false) }
  }

  async function takeSnapshot() {
    setSnapBusy(true); setSnapMsg(null)
    try {
      const s = await createSnapshot(device.id)
      setSnapMsg({ ok: true, text: `Snapshot ${s.id} created.` })
      snapshots.refresh()
    } catch (e) {
      setSnapMsg({ ok: false, text: describeError(e) })
    } finally {
      setSnapBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-bold">{device.name}</h2>
            <p className="text-sm text-slate-500">{device.model} · {device.host}:{device.port}</p>
          </div>
          {status.data && <StatusBadge status={reachableStatus(status.data.reachable)} />}
        </div>
        <div className="mt-3 text-sm text-slate-600">
          {status.loading && !status.data && 'Checking status…'}
          {status.error && <span className="text-red-600">{describeError(status.error)}</span>}
          {status.data && <>Last checked: {fmt(status.data.checked_at)}{status.data.error && <span className="text-red-600"> · {status.data.error}</span>}</>}
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">Running configuration</h3>
          <button onClick={loadConfig} disabled={configLoading}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50">
            {configLoading ? 'Loading…' : config ? 'Reload config' : 'Load config'}
          </button>
        </div>
        {configError && <p className="mb-2 text-red-600">{describeError(configError)}</p>}
        {config && <p className="mb-2 text-xs text-slate-500">Retrieved {fmt(config.retrieved_at)}</p>}
        {config ? <XmlViewer xml={config.xml} /> : !configError && <p className="text-sm text-slate-500">Click “Load config” to fetch the running configuration.</p>}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">Snapshots</h3>
          <button onClick={takeSnapshot} disabled={snapBusy}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50">
            {snapBusy ? 'Saving…' : 'Take snapshot'}
          </button>
        </div>
        {snapMsg && <p className={`mb-2 text-sm ${snapMsg.ok ? 'text-emerald-700' : 'text-red-600'}`}>{snapMsg.text}</p>}
        {snapshots.loading && !snapshots.data && <p className="text-slate-500">Loading…</p>}
        {snapshots.error && <p className="text-red-600">{describeError(snapshots.error)}</p>}
        {snapshots.data?.length === 0 && <p className="text-sm text-slate-500">No snapshots yet.</p>}
        {snapshots.data?.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-slate-500">
                <tr><th className="py-1 pr-4 font-medium">ID</th><th className="py-1 pr-4 font-medium">Created</th><th className="py-1 font-medium">Checksum</th></tr>
              </thead>
              <tbody>
                {snapshots.data.map(s => (
                  <tr key={s.id} className="border-t border-slate-100">
                    <td className="py-1.5 pr-4 font-mono">{s.id}</td>
                    <td className="py-1.5 pr-4">{fmt(s.created_at)}</td>
                    <td className="py-1.5 font-mono text-slate-500">{s.checksum}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
