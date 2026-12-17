import Icon from './Icon'
import { getDevices } from '../api/client'
import { usePolling } from '../hooks/usePolling'

export const NAV = [
  { page: 'overview', label: 'Overview', icon: 'overview' },
  { page: 'devices', label: 'Devices', icon: 'devices' },
  { page: 'changes', label: 'Change requests', icon: 'changes' },
  { page: 'snapshots', label: 'Snapshots', icon: 'snapshots' },
  { page: 'audit', label: 'Audit log', icon: 'audit' },
]

const DOT = { true: 'bg-ok', false: 'bg-bad', null: 'bg-subtle' }

function NavItem({ active, collapsed, onClick, children, label }) {
  return (
    <button onClick={onClick} title={collapsed ? label : undefined} aria-current={active ? 'page' : undefined}
      className={`flex h-8 shrink-0 cursor-pointer items-center gap-2.5 rounded-md px-2.5 text-[13px] whitespace-nowrap ${
        active ? 'bg-sel text-fg' : 'text-muted hover:bg-hover hover:text-fg'
      } ${collapsed ? 'md:justify-center md:px-0' : ''}`}>
      {children}
    </button>
  )
}

export default function Sidebar({ route, navigate, collapsed, onToggleCollapsed, theme, onToggleTheme, mock, onToggleMock, operator }) {
  const devices = usePolling(getDevices, 5000, [mock])
  const hide = collapsed ? 'md:hidden' : ''

  return (
    <aside className={`flex w-full shrink-0 flex-col gap-4 border-b border-line bg-panel p-3 md:min-h-screen md:border-b-0 md:border-r ${collapsed ? 'md:w-16' : 'md:w-60'}`}>
      {/* Workspace */}
      <div className={`flex items-center gap-2 ${collapsed ? 'md:flex-col' : ''}`}>
        <div className="flex min-w-0 flex-1 items-center gap-2.5 px-1.5 py-1">
          <span className="flex size-6 shrink-0 items-center justify-center rounded-md bg-accent text-[13px] font-semibold text-white">R</span>
          <span className={`flex min-w-0 flex-col leading-tight ${hide}`}>
            <span className="text-[13px] font-semibold text-fg">RevertOps</span>
            <span className="text-xs text-subtle">Virtual lab</span>
          </span>
        </div>
        <button onClick={onToggleCollapsed} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden size-8 cursor-pointer items-center justify-center rounded-md text-subtle hover:bg-hover hover:text-fg md:inline-flex">
          <Icon name="sidebar" />
        </button>
      </div>

      {/* Main navigation */}
      <nav aria-label="Main" className="flex gap-0.5 overflow-x-auto md:flex-col md:overflow-visible">
        {NAV.map(n => (
          <NavItem key={n.page} label={n.label} collapsed={collapsed} active={route.page === n.page} onClick={() => navigate(n.page)}>
            <Icon name={n.icon} />
            <span className={hide}>{n.label}</span>
          </NavItem>
        ))}
      </nav>

      {/* Device shortcuts */}
      <div className="hidden flex-col gap-0.5 md:flex">
        <p className={`px-2.5 pb-1 text-xs text-subtle ${hide}`}>Lab devices</p>
        {devices.data?.map(d => (
          <NavItem key={d.id} label={d.name} collapsed={collapsed} active={route.page === 'devices' && route.id === d.id}
            onClick={() => navigate('devices', { id: d.id })}>
            <span className={`mx-1 size-2 shrink-0 rounded-full ${DOT[String(d.reachable ?? null)]}`} />
            <span className={`flex-1 text-left ${hide}`}>{d.name}</span>
            <span className={`font-mono text-xs text-subtle ${hide}`}>:{d.port}</span>
          </NavItem>
        ))}
        {devices.error && !collapsed && <p className="px-2.5 text-xs text-bad">Devices unavailable</p>}
      </div>

      {/* Settings */}
      <div className="flex flex-wrap gap-0.5 border-line md:mt-auto md:flex-col md:flex-nowrap md:border-t md:pt-3">
        <NavItem label="Switch theme" collapsed={collapsed} onClick={onToggleTheme}>
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
          <span className={hide}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>
        </NavItem>
        <label title={collapsed ? 'Mock data' : undefined}
          className={`flex h-8 cursor-pointer items-center gap-2.5 rounded-md px-2.5 text-[13px] text-muted hover:bg-hover hover:text-fg ${collapsed ? 'md:justify-center md:px-0' : ''}`}>
          <Icon name="database" />
          <span className={`flex-1 ${hide}`}>Mock data</span>
          <input type="checkbox" checked={mock} onChange={e => onToggleMock(e.target.checked)} className="peer sr-only" />
          <span aria-hidden="true" className={`relative h-4 w-7 rounded-full transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-accent ${mock ? 'bg-accent' : 'bg-line'} ${hide}`}>
            <span className={`absolute top-0.5 size-3 rounded-full bg-white transition-all ${mock ? 'left-3.5' : 'left-0.5'}`} />
          </span>
        </label>
        <div className={`hidden items-center gap-2.5 px-2.5 pt-2 md:flex ${collapsed ? 'md:justify-center md:px-0' : ''}`}>
          <span className="flex size-6 shrink-0 items-center justify-center rounded-full border border-line text-[11px] font-semibold text-fg">
            {(operator || '?').slice(0, 1).toUpperCase()}
          </span>
          <span className={`flex min-w-0 flex-col leading-tight ${hide}`}>
            <span className="truncate text-[13px] text-fg">{operator || 'No operator set'}</span>
            <span className="text-xs text-subtle">Operator label</span>
          </span>
        </div>
      </div>
    </aside>
  )
}
