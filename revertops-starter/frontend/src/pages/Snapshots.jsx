import { getDevices, getDeviceSnapshots, getSnapshot } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Card, Tabs, Table, Th, Td, Row, Empty, ErrorNote, Loading, Drawer } from '../components/ui'
import XmlViewer from '../components/XmlViewer'
import { dateTime } from '../lib/format'

// There is no "all snapshots" endpoint, so ask each device and merge the lists.
async function getAllSnapshots() {
  const devices = await getDevices()
  const lists = await Promise.all(devices.map(d => getDeviceSnapshots(d.id)))
  return lists.flat().sort((a, b) => b.created_at.localeCompare(a.created_at))
}

export default function Snapshots({ route, navigate, mock }) {
  const devices = usePolling(getDevices, 0, [mock])
  const snaps = usePolling(getAllSnapshots, 5000, [mock])
  const filter = route.filter || 'ALL'
  const list = snaps.data || []
  const rows = list.filter(s => filter === 'ALL' || s.device_id === filter)
  const tabs = [
    { key: 'ALL', label: 'All', count: snaps.data ? list.length : null },
    ...(devices.data || []).map(d => ({ key: d.id, label: d.name, count: snaps.data ? list.filter(s => s.device_id === d.id).length : null })),
  ]

  return (
    <div className="flex flex-1 flex-wrap">
      <main className="flex min-w-0 flex-[999_1_560px] flex-col gap-5 p-5">
        <Card className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2.5">
            <Tabs items={tabs} value={filter} onChange={key => navigate('snapshots', { filter: key })} />
            <span className="ml-auto text-xs text-subtle">Taken before every change</span>
          </div>
          {snaps.loading && !snaps.data && <Loading rows={5} />}
          {snaps.error && <div className="p-4"><ErrorNote error={snaps.error} /></div>}
          {snaps.data && rows.length === 0 && <Empty title="No snapshots" hint="Take one from the Devices page, or submit a change request." />}
          {rows.length > 0 && (
            <Table minWidth={560}>
              <thead><tr><Th style={{ width: '25%' }}>Snapshot</Th><Th style={{ width: '15%' }}>Device</Th><Th style={{ width: '30%' }}>Created</Th><Th>Checksum</Th></tr></thead>
              <tbody>
                {rows.map(s => (
                  <Row key={s.id} selected={route.id === s.id} onSelect={() => navigate('snapshots', { id: s.id, filter })}>
                    <Td><span className="font-mono text-xs">{s.id}</span></Td>
                    <Td><span className="font-medium">{s.device_id?.toUpperCase()}</span></Td>
                    <Td><span className="font-mono text-xs text-muted">{dateTime(s.created_at)}</span></Td>
                    <Td><span className="font-mono text-xs text-subtle">{s.checksum}</span></Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </main>

      {route.id ? (
        <Drawer title={route.id} onClose={() => navigate('snapshots', { filter })}>
          <SnapshotDetail id={route.id} mock={mock} />
        </Drawer>
      ) : (
        <Drawer title="Details">
          <Empty title="Select a snapshot" hint="View the configuration it saved before a change." />
        </Drawer>
      )}
    </div>
  )
}

function SnapshotDetail({ id, mock }) {
  const q = usePolling(() => getSnapshot(id), 0, [id, mock])
  if (q.loading && !q.data) return <Loading rows={6} />
  if (q.error) return <ErrorNote error={q.error} />
  const s = q.data
  return (
    <>
      <dl className="grid grid-cols-[96px_1fr] gap-y-2.5 text-[13px]">
        <dt className="text-subtle">Device</dt><dd className="text-fg">{s.device_id?.toUpperCase()}</dd>
        <dt className="text-subtle">Created</dt><dd className="font-mono text-xs text-fg">{dateTime(s.created_at)}</dd>
        <dt className="text-subtle">Checksum</dt><dd className="font-mono text-xs text-fg">{s.checksum}</dd>
      </dl>
      <div className="flex flex-col gap-2 border-t border-line pt-4">
        <p className="text-xs text-subtle">Saved configuration</p>
        <XmlViewer 
          xml={s.managed_xml ?? s.xml}
          maxHeight={480}
        />
      </div>
    </>
  )
}
