import { useState } from 'react'
import {
  getChangeRequests, getChangeRequest, getDevices, getDeviceSnapshots, getSnapshot, getAuditLogs, describeError,
} from '../api/client'
import { usePolling } from '../hooks/usePolling'
import StatusBadge from '../components/StatusBadge'
import TransactionResult from '../components/TransactionResult'
import XmlViewer from '../components/XmlViewer'

const fmt = (iso) => (iso ? new Date(iso).toLocaleString() : '—')
const card = 'rounded-xl border border-slate-200 bg-white p-5 shadow-sm'

function States({ q, emptyText }) {
  return (
    <>
      {q.loading && !q.data && <p className="text-slate-500">Loading…</p>}
      {q.error && <p className="text-red-600">{describeError(q.error)}</p>}
      {q.data?.length === 0 && <p className="text-sm text-slate-500">{emptyText}</p>}
    </>
  )
}

export default function History({ mock }) {
  const [tab, setTab] = useState('transactions')
  const tabs = [
    ['transactions', 'Transactions'],
    ['snapshots', 'Snapshots'],
    ['audit', 'Audit log'],
  ]
  return (
    <div className="space-y-4">
      <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
        {tabs.map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${tab === id ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'}`}>
            {label}
          </button>
        ))}
      </div>
      {tab === 'transactions' && <Transactions mock={mock} />}
      {tab === 'snapshots' && <Snapshots mock={mock} />}
      {tab === 'audit' && <AuditLog mock={mock} />}
    </div>
  )
}

function Transactions({ mock }) {
  const list = usePolling(getChangeRequests, 5000, [mock])
  const [selectedId, setSelectedId] = useState(null)
  const detail = usePolling(() => (selectedId ? getChangeRequest(selectedId) : Promise.resolve(null)), 0, [selectedId, mock])

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
      <section className={card}>
        <h2 className="mb-3 font-semibold">Change requests</h2>
        <States q={list} emptyText="No change requests yet." />
        {list.data?.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-slate-500">
                <tr>
                  <th className="py-1 pr-3 font-medium">ID</th>
                  <th className="py-1 pr-3 font-medium">Device</th>
                  <th className="py-1 pr-3 font-medium">Status</th>
                  <th className="py-1 pr-3 font-medium">Webex</th>
                  <th className="py-1 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {list.data.map(t => (
                  <tr key={t.id} onClick={() => setSelectedId(t.id)}
                    className={`cursor-pointer border-t border-slate-100 hover:bg-slate-50 ${selectedId === t.id ? 'bg-slate-100' : ''}`}>
                    <td className="py-2 pr-3 font-mono text-xs">{t.id}</td>
                    <td className="py-2 pr-3">{t.device_id?.toUpperCase()}</td>
                    <td className="py-2 pr-3"><StatusBadge status={t.status} /></td>
                    <td className="py-2 pr-3"><StatusBadge status={t.notification_status} /></td>
                    <td className="py-2 text-xs text-slate-500">{fmt(t.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div>
        {!selectedId && <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">Click a change request to see its details.</div>}
        {selectedId && detail.loading && !detail.data && <div className={card}>Loading…</div>}
        {selectedId && detail.error && <div className={card}><p className="text-red-600">{describeError(detail.error)}</p></div>}
        {detail.data && <TransactionResult tx={detail.data} />}
      </div>
    </div>
  )
}

function Snapshots({ mock }) {
  const devices = usePolling(getDevices, 0, [mock])
  const [deviceId, setDeviceId] = useState('')
  const current = deviceId || devices.data?.[0]?.id || ''
  const snaps = usePolling(() => (current ? getDeviceSnapshots(current) : Promise.resolve([])), 5000, [current, mock])
  const [snapId, setSnapId] = useState(null)
  const snap = usePolling(() => (snapId ? getSnapshot(snapId) : Promise.resolve(null)), 0, [snapId, mock])

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1.3fr]">
      <section className={card}>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Snapshots</h2>
          <select value={current} onChange={e => { setDeviceId(e.target.value); setSnapId(null) }}
            className="rounded-lg border border-slate-300 px-2 py-1 text-sm">
            {devices.data?.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </div>
        {devices.error && <p className="text-red-600">{describeError(devices.error)}</p>}
        <States q={snaps} emptyText="No snapshots for this device yet." />
        <ul className="space-y-1">
          {snaps.data?.map(s => (
            <li key={s.id}>
              <button onClick={() => setSnapId(s.id)}
                className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm ${snapId === s.id ? 'bg-slate-100' : 'hover:bg-slate-50'}`}>
                <span className="font-mono">{s.id}</span>
                <span className="text-xs text-slate-500">{fmt(s.created_at)}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className={card}>
        {!snapId && <p className="text-center text-sm text-slate-500">Click a snapshot to view its saved configuration.</p>}
        {snapId && snap.loading && !snap.data && <p className="text-slate-500">Loading…</p>}
        {snapId && snap.error && <p className="text-red-600">{describeError(snap.error)}</p>}
        {snap.data && (
          <>
            <h3 className="font-semibold">{snap.data.id}</h3>
            <p className="mb-3 text-xs text-slate-500">
              {snap.data.device_id?.toUpperCase()} · {fmt(snap.data.created_at)} · checksum <span className="font-mono">{snap.data.checksum}</span>
            </p>
            <XmlViewer xml={snap.data.xml} />
          </>
        )}
      </section>
    </div>
  )
}

function AuditLog({ mock }) {
  const logs = usePolling(getAuditLogs, 5000, [mock])
  return (
    <section className={card}>
      <h2 className="mb-3 font-semibold">Audit log <span className="text-sm font-normal text-slate-500">(newest first)</span></h2>
      <States q={logs} emptyText="No events recorded yet." />
      {logs.data?.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-slate-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Time</th>
                <th className="py-1 pr-3 font-medium">Event</th>
                <th className="py-1 pr-3 font-medium">Device</th>
                <th className="py-1 pr-3 font-medium">Transaction</th>
                <th className="py-1 font-medium">Details</th>
              </tr>
            </thead>
            <tbody>
              {logs.data.map(ev => (
                <tr key={ev.id} className="border-t border-slate-100 align-top">
                  <td className="whitespace-nowrap py-2 pr-3 text-xs text-slate-500">{fmt(ev.created_at)}</td>
                  <td className="py-2 pr-3 font-medium">{ev.event?.replaceAll('_', ' ')}</td>
                  <td className="py-2 pr-3">{ev.device_id?.toUpperCase()}</td>
                  <td className="py-2 pr-3 font-mono text-xs">{ev.transaction_id || '—'}</td>
                  <td className="py-2 text-slate-600">{typeof ev.details === 'string' ? ev.details : JSON.stringify(ev.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
