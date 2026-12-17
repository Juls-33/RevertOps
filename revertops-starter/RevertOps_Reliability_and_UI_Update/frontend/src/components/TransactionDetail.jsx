import { getChangeRequest } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Chip, ToneText, Button, ErrorNote, Loading } from './ui'
import { TX, NOTIF, OP, OP_NAMES, lookup } from '../lib/status'
import { dateTime } from '../lib/format'

export default function TransactionDetail({ id, mock, navigate }) {
  const q = usePolling(() => getChangeRequest(id), 5000, [id, mock])
  if (q.loading && !q.data) return <Loading rows={6} />
  if (q.error) return <ErrorNote error={q.error} />
  const t = q.data
  const st = lookup(TX, t.status)
  const rollback = t.status === 'SUCCESS' || t.status === 'FAILED_NO_CHANGE'
    ? { label: 'Not needed', tone: 'neu' }
    : t.rollback_verified ? { label: 'Verified restored', tone: 'ok' } : { label: 'Not confirmed', tone: 'bad' }

  return (
    <>
      <div className="flex flex-col gap-2.5">
        <h2 className="text-lg leading-snug font-semibold text-fg">{t.reason}</h2>
        <div><Chip s={st} /></div>
        {st.summary && <p className="text-[13px] leading-relaxed text-muted">{st.summary}</p>}
      </div>

      <dl className="grid grid-cols-[96px_1fr] gap-y-2.5 text-[13px]">
        <dt className="text-subtle">Device</dt><dd className="text-fg">{t.device_id?.toUpperCase()}</dd>
        <dt className="text-subtle">Operator</dt><dd className="text-fg">{t.actor}</dd>
        <dt className="text-subtle">Snapshot</dt><dd className="font-mono text-xs text-fg">{t.snapshot_id || '—'}</dd>
        <dt className="text-subtle">Started</dt><dd className="font-mono text-xs text-fg">{dateTime(t.created_at)}</dd>
      </dl>

      <div className="flex flex-col gap-2">
        <p className="text-xs text-subtle">Operations</p>
        {t.operations?.map(op => (
          <div key={op.index} className="flex items-center gap-2.5 rounded-md border border-line bg-card px-2.5 py-2">
            <span className="font-mono text-[11px] text-subtle">{op.index}</span>
            <span className="flex-1 text-[13px] text-fg">{OP_NAMES[op.index] || `Operation ${op.index}`}</span>
            <ToneText s={lookup(OP, op.status)} />
          </div>
        ))}
      </div>

      <div className="flex flex-col gap-2 border-t border-line pt-4 text-[13px]">
        <div className="flex justify-between gap-2"><span className="text-subtle">Rollback</span><ToneText s={rollback} className="text-[13px]" /></div>
        <div className="flex justify-between gap-2"><span className="text-subtle">Webex alert</span><ToneText s={lookup(NOTIF, t.notification_status)} className="text-[13px]" /></div>
      </div>

      {t.error && <p className="rounded-md border border-line bg-card p-2.5 font-mono text-xs leading-relaxed text-muted">{t.error}</p>}

      <div className="mt-auto flex gap-2">
        <Button className="flex-1" disabled={!t.snapshot_id} onClick={() => navigate('snapshots', { id: t.snapshot_id, filter: t.device_id })}>View snapshot</Button>
        <Button className="flex-1" onClick={() => navigate('audit', { tx: t.id })}>Audit trail</Button>
      </div>
    </>
  )
}
