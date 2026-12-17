import { getHealth, getDevicesWithStatus, getChangeRequests } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Card, Chip, ToneText, Button, Table, Th, Td, Row, Empty, ErrorNote, Loading } from '../components/ui'
import { Sparkline, MiniBars } from '../components/Charts'
import Icon from '../components/Icon'
import { TX, lookup, reach } from '../lib/status'
import { time, isSameLocalDay } from '../lib/format'

// Counts per day for the last `days` days, oldest first
function perDay(items, days, pick = () => true) {
  const out = []
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(); d.setDate(d.getDate() - i)
    out.push(items.filter(t => pick(t) && isSameLocalDay(t.created_at, d)).length)
  }
  return out
}

function Stat({ label, value, extra, foot, loading }) {
  return (
    <Card className="flex flex-col gap-2 px-4 py-3.5">
      <p className="text-xs text-muted">{label}</p>
      <div className="flex min-h-8 items-end justify-between gap-2">
        <p className="font-mono text-2xl font-medium text-fg">{loading ? '—' : value}</p>
        {!loading && extra}
      </div>
      <p className="text-xs text-subtle">{foot}</p>
    </Card>
  )
}

export default function Overview({ navigate, mock }) {
  const health = usePolling(getHealth, 5000, [mock])
  const devices = usePolling(getDevicesWithStatus, 5000, [mock])
  const txs = usePolling(getChangeRequests, 5000, [mock])

  const list = txs.data || []
  const week = Date.now() - 7 * 86400000
  const lastWeek = list.filter(t => new Date(t.created_at).getTime() >= week)
  const daily = perDay(list, 7)
  const today = daily[6]
  const diff = today - daily[5]
  const rollbacks = lastWeek.filter(t => t.status === 'ROLLED_BACK')
  const verified = rollbacks.filter(t => t.rollback_verified).length
  const unresolved = lastWeek.filter(t => t.status === 'UNRESOLVED').length
  const sent = lastWeek.filter(t => t.notification_status === 'SENT').length
  const failed = lastWeek.filter(t => t.notification_status === 'FAILED').length
  const reachable = devices.data?.filter(d => d.reachable === true).length ?? 0
  const unchecked = devices.data?.filter(d => d.reachable == null).map(d => d.name) ?? []
  const unreachable = devices.data?.filter(d => d.reachable === false).length ?? 0

  return (
    <main className="flex min-w-0 flex-1 flex-col gap-5 p-5">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3">
        <Stat label="Devices reachable" loading={!devices.data}
          value={<>{reachable}<span className="text-subtle">/{devices.data?.length ?? 0}</span></>}
          extra={<div className="flex gap-1 pb-1.5" aria-hidden="true">{devices.data?.map(d => (
            <span key={d.id} className={`h-1.5 w-[18px] rounded-sm ${d.reachable === true ? 'bg-ok' : d.reachable === false ? 'bg-bad' : 'bg-warn'}`} />
          ))}</div>}
          foot={devices.error ? 'Could not load devices' : !devices.data ? 'Checking devices…' : unreachable || unchecked.length ? `${unreachable} unreachable · ${unchecked.length} unknown` : 'All devices answered'} />
        <Stat label="Change requests today" loading={!txs.data} value={today}
          extra={<Sparkline values={daily} />}
          foot={!txs.data ? (txs.error ? 'Could not load change requests' : ' ') : <><span className={diff > 0 ? 'text-ok' : diff < 0 ? 'text-bad' : ''}>{diff > 0 ? '+' : ''}{diff}</span> vs yesterday</>} />
        <Stat label="Automatic rollbacks · 7 days" loading={!txs.data} value={rollbacks.length}
          extra={<MiniBars values={perDay(list, 7, t => t.status === 'ROLLED_BACK')} />}
          foot={!txs.data ? ' ' : unresolved ? <span className="text-bad">{unresolved} unresolved · check device</span> : `${verified} of ${rollbacks.length} verified restored`} />
        <Stat label="Webex incidents · 7 days" loading={!txs.data}
          value={<>{sent}<span className="text-sm text-subtle"> sent</span></>}
          extra={failed > 0 && <Chip s={{ label: `${failed} failed`, tone: 'bad' }} className="mb-1" />}
          foot="Delivery tracked separately" />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Card className="min-w-0">
          <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
            <h2 className="text-[13px] font-medium text-fg">Recent change requests</h2>
            <Button variant="quiet" onClick={() => navigate('changes')}>View all<Icon name="arrow" size={14} /></Button>
          </div>
          {txs.loading && !txs.data && <Loading />}
          {txs.error && <div className="p-4"><ErrorNote error={txs.error} /></div>}
          {txs.data?.length === 0 && (
            <Empty title="No change requests yet" hint="Submit one to see it here.">
              <Button variant="primary" onClick={() => navigate('changes', { mode: 'new' })}>New change</Button>
            </Empty>
          )}
          {list.length > 0 && (
            <Table minWidth={560}>
              <thead><tr><Th style={{ width: '16%' }}>ID</Th><Th style={{ width: '10%' }}>Device</Th><Th>Reason</Th><Th style={{ width: '20%' }}>Status</Th><Th style={{ width: '14%' }}>Time</Th></tr></thead>
              <tbody>
                {list.slice(0, 6).map(t => (
                  <Row key={t.id} onSelect={() => navigate('changes', { id: t.id })}>
                    <Td><span className="font-mono text-xs">{t.id}</span></Td>
                    <Td><span className="font-medium">{t.device_id?.toUpperCase()}</span></Td>
                    <Td><span className="text-muted">{t.reason}</span></Td>
                    <Td><Chip s={lookup(TX, t.status)} /></Td>
                    <Td><span className="font-mono text-xs text-subtle">{time(t.created_at)}</span></Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        <Card>
          <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
            <h2 className="text-[13px] font-medium text-fg">Lab devices</h2>
            <span className="text-xs text-subtle">Backend: <ToneText s={health.error ? { label: 'unavailable', tone: 'bad' } : health.data ? { label: health.data.status, tone: 'ok' } : { label: 'checking', tone: 'neu' }} /></span>
          </div>
          {devices.loading && !devices.data && <Loading />}
          {devices.error && <div className="p-4"><ErrorNote error={devices.error} /></div>}
          <ul className="divide-y divide-line">
            {devices.data?.map(d => (
              <li key={d.id}>
                <button onClick={() => navigate('devices', { id: d.id })} className="flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-3 text-left hover:bg-hover">
                  <span>
                    <span className="block text-[13px] font-medium text-fg">{d.name}</span>
                    <span className="block font-mono text-xs text-subtle">{d.host}:{d.port}</span>
                    <span className="block text-[11px] text-subtle">{d.checked_at ? `Checked ${time(d.checked_at)}` : 'Status not confirmed'}</span>
                  </span>
                  <Chip s={reach(d.reachable)} />
                </button>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </main>
  )
}
