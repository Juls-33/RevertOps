import { getHealth, getDevices, getChangeRequests, describeError } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import StatusBadge, { reachableStatus } from '../components/StatusBadge'

function Card({ title, children }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-sm font-medium text-slate-500">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  )
}

export default function Overview({ mock }) {
  const health = usePolling(getHealth, 5000, [mock])
  const devices = usePolling(getDevices, 5000, [mock])
  const txs = usePolling(getChangeRequests, 5000, [mock])

  return (
    <div className="grid gap-4 md:grid-cols-3">
      <Card title="Backend health">
        <p className="text-xl font-semibold" aria-live="polite">
          {health.loading && !health.data ? 'Checking…' : health.error ? 'Unavailable' : health.data?.status}
        </p>
      </Card>

      <Card title="Devices">
        {devices.loading && !devices.data && <p className="text-slate-500">Loading…</p>}
        {devices.error && <p className="text-red-600">{describeError(devices.error)}</p>}
        {devices.data?.length === 0 && <p className="text-slate-500">No devices.</p>}
        <ul className="space-y-2">
          {devices.data?.map(d => (
            <li key={d.id} className="flex items-center justify-between">
              <span className="font-medium">{d.name}</span>
              <StatusBadge status={reachableStatus(d.reachable)} />
            </li>
          ))}
        </ul>
      </Card>

      <Card title="Latest transactions">
        {txs.loading && !txs.data && <p className="text-slate-500">Loading…</p>}
        {txs.error && <p className="text-red-600">{describeError(txs.error)}</p>}
        {txs.data?.length === 0 && <p className="text-slate-500">No transactions yet.</p>}
        <ul className="space-y-2">
          {txs.data?.slice(0, 5).map(t => (
            <li key={t.id} className="flex items-center justify-between gap-2">
              <span className="text-sm">{t.id} · {t.device_id.toUpperCase()}</span>
              <StatusBadge status={t.status} />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
