import Icon from './Icon'
import { Button } from './ui'
import { NAV } from './Sidebar'
import { getHealth } from '../api/client'
import { usePolling } from '../hooks/usePolling'

export default function Topbar({ route, navigate, mock }) {
  const current = NAV.find(n => n.page === route.page)
  const health = usePolling(getHealth, 5000, [mock])
  const adapterMode = health.data?.adapter_mode
  const modeLabel = mock ? 'Sample data' : health.error ? 'API unavailable' : adapterMode === 'real' ? 'Live NETCONF' : adapterMode === 'fake' ? 'API · simulated devices' : 'API mode unconfirmed'
  const modeTone = mock || adapterMode !== 'real' ? 'text-warn' : 'text-ok' 
  return (
    <header className="flex min-h-14 flex-wrap items-center gap-3 border-b border-line px-5 py-2">
      <nav aria-label="Breadcrumb" className="mr-auto flex min-w-0 items-center gap-2 text-[13px] text-muted">
        <button onClick={() => navigate('overview')} className="cursor-pointer hover:text-fg">Lab</button>
        <span className="text-subtle">/</span>
        <span className={route.id ? '' : 'font-medium text-fg'}>{current?.label}</span>
        {route.id && <><span className="text-subtle">/</span><span className="truncate font-mono text-xs text-fg">{route.page === 'devices' ? route.id.toUpperCase() : route.id}</span></>}
        <span className={`ml-2 inline-flex h-[22px] items-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium ${modeTone}`}><span className="size-1.5 rounded-full bg-current" />{modeLabel}</span>
      </nav>
      <Button variant="primary" onClick={() => navigate('changes', { mode: 'new' })}>
        <Icon name="plus" size={14} />New change
      </Button>
    </header>
  )
}
