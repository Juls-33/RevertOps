import StatusBadge from './StatusBadge'

// Labels for the 3 fixed operations, in contract order
export const OPERATION_LABELS = {
  1: 'Set eth1 description',
  2: 'Configure Loopback100 IPv4',
  3: 'Set eth2 enabled state',
}

const STATUS_TEXT = {
  SUCCESS: 'All three changes were applied and verified.',
  ROLLED_BACK: 'A change failed, and the device was restored to its original configuration.',
  FAILED_NO_CHANGE: 'The request failed before any change was made. The device is unchanged.',
  UNRESOLVED: 'The request failed and the original configuration could NOT be confirmed. Check the device manually.',
}

const fmt = (iso) => (iso ? new Date(iso).toLocaleString() : '—')

// Shows one transaction result: overall status, each operation, rollback and Webex status.
export default function TransactionResult({ tx }) {
  const border = {
    SUCCESS: 'border-emerald-300',
    ROLLED_BACK: 'border-amber-300',
    FAILED_NO_CHANGE: 'border-slate-300',
    UNRESOLVED: 'border-red-500',
  }[tx.status] || 'border-slate-200'

  return (
    <section className={`rounded-xl border-2 ${border} bg-white p-5 shadow-sm`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-semibold">Transaction {tx.id}</h3>
        <StatusBadge status={tx.status} />
      </div>
      <p className="mt-1 text-sm text-slate-600">{STATUS_TEXT[tx.status] || ''}</p>
      {tx.error && (
        <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">Error: {tx.error}</p>
      )}

      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
        <div><dt className="text-slate-500">Device</dt><dd className="font-medium">{tx.device_id?.toUpperCase()}</dd></div>
        <div><dt className="text-slate-500">Actor</dt><dd className="font-medium">{tx.actor}</dd></div>
        <div><dt className="text-slate-500">Snapshot</dt><dd className="font-mono">{tx.snapshot_id || '—'}</dd></div>
        <div><dt className="text-slate-500">Time</dt><dd>{fmt(tx.created_at)}</dd></div>
        <div className="col-span-2 sm:col-span-4"><dt className="text-slate-500">Reason</dt><dd>{tx.reason}</dd></div>
      </dl>

      <h4 className="mt-5 text-sm font-semibold text-slate-700">Operations</h4>
      <ol className="mt-2 space-y-1.5">
        {tx.operations?.map(op => (
          <li key={op.index} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm">
            <span>{op.index}. {OPERATION_LABELS[op.index] || `Operation ${op.index}`}</span>
            <StatusBadge status={op.status} />
          </li>
        ))}
      </ol>

      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-slate-200 p-3">
          <p className="text-xs font-medium text-slate-500">Rollback verified</p>
          <p className="mt-1 text-sm font-semibold">
            {tx.status === 'SUCCESS' ? 'Not needed' : tx.rollback_verified ? 'Yes — original state confirmed' : 'No'}
          </p>
        </div>
        <div className="rounded-lg border border-slate-200 p-3">
          <p className="text-xs font-medium text-slate-500">Webex notification</p>
          <div className="mt-1"><StatusBadge status={tx.notification_status} /></div>
        </div>
      </div>
    </section>
  )
}
