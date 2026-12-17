import { useState } from 'react'
import { getChangeRequests } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Card, Chip, ToneText, Button, Tabs, Table, Th, Td, Row, Empty, ErrorNote, Loading, Drawer } from '../components/ui'
import TransactionDetail from '../components/TransactionDetail'
import NewChangeForm from '../components/NewChangeForm'
import Icon from '../components/Icon'
import { TX, NOTIF, lookup } from '../lib/status'
import { dateTime } from '../lib/format'

const FILTERS = [
  ['ALL', 'All'], ['SUCCESS', 'Success'], ['ROLLED_BACK', 'Rolled back'], ['UNRESOLVED', 'Unresolved'], ['FAILED_NO_CHANGE', 'No change'],
]

export default function ChangeRequests({ route, navigate, mock, operator, onOperator }) {
  const txs = usePolling(getChangeRequests, 5000, [mock])
  const [filter, setFilter] = useState('ALL')
  const list = txs.data || []
  const rows = list.filter(t => filter === 'ALL' || t.status === filter)
  const tabs = FILTERS.map(([key, label]) => ({ key, label, count: txs.data ? (key === 'ALL' ? list.length : list.filter(t => t.status === key).length) : null }))

  return (
    <div className="flex flex-1 flex-wrap">
      <main className="flex min-w-0 flex-[999_1_560px] flex-col gap-5 p-5">
        <Card className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2.5">
            <Tabs items={tabs} value={filter} onChange={setFilter} />
            <span className="ml-auto text-xs text-subtle">Auto-refresh 5s</span>
          </div>
          {txs.loading && !txs.data && <Loading rows={5} />}
          {txs.error && <div className="p-4"><ErrorNote error={txs.error} /></div>}
          {txs.data && rows.length === 0 && (
            list.length === 0
              ? <Empty title="No change requests yet" hint="Each request backs up the device, applies 3 changes and attempts verified recovery on failure.">
                  <Button variant="primary" onClick={() => navigate('changes', { mode: 'new' })}><Icon name="plus" size={14} />New change</Button>
                </Empty>
              : <Empty title="Nothing with this status" hint="Try another filter." />
          )}
          {rows.length > 0 && (
            <Table minWidth={760}>
              <thead>
                <tr>
                  <Th style={{ width: '11%' }}>ID</Th><Th style={{ width: '8%' }}>Device</Th><Th>Reason</Th>
                  <Th style={{ width: '11%' }}>Operator</Th><Th style={{ width: '15%' }}>Status</Th>
                  <Th style={{ width: '9%' }}>Webex</Th><Th style={{ width: '15%' }}>Time</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map(t => (
                  <Row key={t.id} selected={route.id === t.id} onSelect={() => navigate('changes', { id: t.id })}>
                    <Td><span className="font-mono text-xs">{t.id}</span></Td>
                    <Td><span className="font-medium">{t.device_id?.toUpperCase()}</span></Td>
                    <Td><span className="text-muted">{t.reason}</span></Td>
                    <Td><span className="text-muted">{t.actor}</span></Td>
                    <Td><Chip s={lookup(TX, t.status)} /></Td>
                    <Td><ToneText s={lookup(NOTIF, t.notification_status)} /></Td>
                    <Td><span className="font-mono text-xs text-subtle">{dateTime(t.created_at)}</span></Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </main>

      {route.mode === 'new' ? (
        <Drawer title="New change" onClose={() => navigate('changes')}>
          <NewChangeForm key={String(mock)} mock={mock} initialDevice={route.device} operator={operator} onOperator={onOperator} transactions={list}
            onReview={() => { txs.refresh(); navigate('changes') }}
            onDone={tx => { txs.refresh(); navigate('changes', { id: tx.id }) }} />
        </Drawer>
      ) : route.id ? (
        <Drawer title={route.id} onClose={() => navigate('changes')}>
          <TransactionDetail id={route.id} mock={mock} navigate={navigate} />
        </Drawer>
      ) : (
        <Drawer title="Details">
          <Empty title="Select a change request" hint="Its operations, rollback and Webex status will show here.">
            <Button onClick={() => navigate('changes', { mode: 'new' })}><Icon name="plus" size={14} />New change</Button>
          </Empty>
        </Drawer>
      )}
    </div>
  )
}
