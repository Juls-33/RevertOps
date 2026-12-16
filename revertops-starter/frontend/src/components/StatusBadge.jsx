// Colored pill for transaction, operation, notification and reachability statuses.
const COLORS = {
  SUCCESS: 'bg-emerald-100 text-emerald-800',
  APPLIED: 'bg-emerald-100 text-emerald-800',
  SENT: 'bg-emerald-100 text-emerald-800',
  ROLLED_BACK: 'bg-amber-100 text-amber-800',
  FAILED_VALIDATION: 'bg-amber-100 text-amber-800',
  PENDING: 'bg-sky-100 text-sky-800',
  FAILED_NO_CHANGE: 'bg-slate-200 text-slate-700',
  DISABLED: 'bg-slate-200 text-slate-700',
  UNKNOWN: 'bg-slate-200 text-slate-700',
  UNRESOLVED: 'bg-red-600 text-white',
  FAILED: 'bg-red-100 text-red-800',
  REACHABLE: 'bg-emerald-100 text-emerald-800',
  UNREACHABLE: 'bg-red-100 text-red-800',
}

export default function StatusBadge({ status }) {
  const label = status ?? 'UNKNOWN'
  const cls = COLORS[label] || 'bg-slate-200 text-slate-700'
  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {label.replaceAll('_', ' ')}
    </span>
  )
}

// reachable is true / false / null (null = not tested yet) per the contract
export function reachableStatus(reachable) {
  if (reachable === true) return 'REACHABLE'
  if (reachable === false) return 'UNREACHABLE'
  return 'UNKNOWN'
}
