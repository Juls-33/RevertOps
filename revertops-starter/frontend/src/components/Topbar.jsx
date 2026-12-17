import Icon from './Icon'
import { Button } from './ui'
import { NAV } from './Sidebar'

export default function Topbar({ route, navigate, mock }) {
  const current = NAV.find(n => n.page === route.page)
  return (
    <header className="flex min-h-14 flex-wrap items-center gap-3 border-b border-line px-5 py-2">
      <nav aria-label="Breadcrumb" className="mr-auto flex min-w-0 items-center gap-2 text-[13px] text-muted">
        <button onClick={() => navigate('overview')} className="cursor-pointer hover:text-fg">Lab</button>
        <span className="text-subtle">/</span>
        <span className={route.id ? '' : 'font-medium text-fg'}>{current?.label}</span>
        {route.id && <><span className="text-subtle">/</span><span className="truncate font-mono text-xs text-fg">{route.page === 'devices' ? route.id.toUpperCase() : route.id}</span></>}
        {mock
          ? <span className="ml-2 inline-flex h-[22px] items-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium text-warn"><span className="size-1.5 rounded-full bg-current" />Sample data</span>
          : <span className="ml-2 inline-flex h-[22px] items-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium text-muted"><span className="size-1.5 rounded-full bg-current" />Live data</span>}
      </nav>
      <Button variant="primary" onClick={() => navigate('changes', { mode: 'new' })}>
        <Icon name="plus" size={14} />New change
      </Button>
    </header>
  )
}
