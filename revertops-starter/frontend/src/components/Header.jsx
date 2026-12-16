const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'devices', label: 'Devices' },
  { id: 'change', label: 'Change Request' },
  { id: 'history', label: 'History & Snapshots' },
]

export default function Header({ page, onNavigate, mock, onToggleMock }) {
  return (
    <header className="border-b border-slate-200 bg-white">
      {mock && (
        <div className="bg-amber-400 px-4 py-1 text-center text-xs font-bold tracking-wide text-amber-950">
          MOCK MODE — sample data only, not real device results
        </div>
      )}
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-3">
        <div className="mr-auto">
          <p className="text-[10px] font-semibold tracking-widest text-slate-500">NETWORK OPERATIONS</p>
          <h1 className="text-xl font-bold">RevertOps</h1>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={mock} onChange={e => onToggleMock(e.target.checked)} />
          Mock data
        </label>
      </div>
      <nav className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4">
        {TABS.map(t => (
          <button
            key={t.id}
            onClick={() => onNavigate(t.id)}
            className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${
              page === t.id ? 'border-slate-900 text-slate-900' : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>
    </header>
  )
}
