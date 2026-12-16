import { getDevices, getAuditLogs } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Card, Tabs, Button, Table, Th, Td, Empty, ErrorNote, Loading } from '../components/ui'
import Icon from '../components/Icon'
import { dateTime } from '../lib/format'

const TONE = { FAILED: 'text-bad', UNVERIFIED: 'text-bad', VERIFIED: 'text-ok', SENT: 'text-ok' }
const tone = (event = '') => Object.entries(TONE).find(([k]) => event.includes(k))?.[1] || 'text-fg'

export default function AuditLog({ route, navigate, mock }) {
  const devices = usePolling(getDevices, 0, [mock])
  const logs = usePolling(getAuditLogs, 5000, [mock])
  const filter = route.filter || 'ALL'
  const list = (logs.data || []).filter(e => !route.tx || e.transaction_id === route.tx)
  const rows = list.filter(e => filter === 'ALL' || e.device_id === filter)
  const tabs = [
    { key: 'ALL', label: 'All', count: logs.data ? list.length : null },
    ...(devices.data || []).map(d => ({ key: d.id, label: d.name, count: logs.data ? list.filter(e => e.device_id === d.id).length : null })),
  ]

  return (
    <main className="flex min-w-0 flex-1 flex-col gap-5 p-5">
      <Card className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2.5">
          <Tabs items={tabs} value={filter} onChange={key => navigate('audit', { filter: key, tx: route.tx })} />
          {route.tx && (
            <span className="inline-flex h-7 items-center gap-1 rounded-md border border-line pr-1 pl-2.5 text-xs text-fg">
              <span className="font-mono">{route.tx}</span>
              <button onClick={() => navigate('audit', { filter })} aria-label="Clear transaction filter"
                className="inline-flex size-5 cursor-pointer items-center justify-center rounded text-subtle hover:bg-hover hover:text-fg">
                <Icon name="close" size={12} />
              </button>
            </span>
          )}
          <span className="ml-auto text-xs text-subtle">Newest first</span>
        </div>
        {logs.loading && !logs.data && <Loading rows={6} />}
        {logs.error && <div className="p-4"><ErrorNote error={logs.error} /></div>}
        {logs.data && rows.length === 0 && <Empty title="No events" hint="Events appear when change requests run." />}
        {rows.length > 0 && (
          <Table minWidth={760}>
            <thead><tr><Th style={{ width: '17%' }}>Time</Th><Th style={{ width: '22%' }}>Event</Th><Th style={{ width: '9%' }}>Device</Th><Th style={{ width: '13%' }}>Transaction</Th><Th>Details</Th></tr></thead>
            <tbody>
              {rows.map(e => (
                <tr key={e.id} className="hover:[&_td]:bg-hover">
                  <Td><span className="font-mono text-xs text-subtle">{dateTime(e.created_at)}</span></Td>
                  <Td><span className={`text-xs font-medium ${tone(e.event)}`}>{e.event?.replaceAll('_', ' ').toLowerCase()}</span></Td>
                  <Td><span className="font-medium">{e.device_id?.toUpperCase()}</span></Td>
                  <Td>{e.transaction_id
                    ? <Button variant="quiet" className="h-7 px-1.5 font-mono text-xs" onClick={() => navigate('changes', { id: e.transaction_id })}>{e.transaction_id}</Button>
                    : <span className="text-subtle">—</span>}</Td>
                  <Td><span className="text-muted">{typeof e.details === 'string' ? e.details : JSON.stringify(e.details)}</span></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </main>
  )
}
