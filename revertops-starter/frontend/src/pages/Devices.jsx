import { useState } from 'react'
import { getDevices, getDeviceStatus, getDeviceConfig, createSnapshot, getDeviceSnapshots } from '../api/client'
import { usePolling } from '../hooks/usePolling'
import { Card, Chip, Button, Table, Th, Td, Row, Empty, ErrorNote, Loading, Drawer } from '../components/ui'
import XmlViewer from '../components/XmlViewer'
import Icon from '../components/Icon'
import { reach } from '../lib/status'
import { dateTime } from '../lib/format'

export default function Devices({ route, navigate, mock }) {
  const devices = usePolling(getDevices, 5000, [mock])
  const selected = devices.data?.find(d => d.id === route.id)

  return (
    <div className="flex flex-1 flex-wrap">
      <main className="flex min-w-0 flex-[999_1_560px] flex-col gap-5 p-5">
        <Card className="min-w-0">
          <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
            <h2 className="text-[13px] font-medium text-fg">Lab devices</h2>
            <span className="text-xs text-subtle">Auto-refresh 5s</span>
          </div>
          {devices.loading && !devices.data && <Loading />}
          {devices.error && <div className="p-4"><ErrorNote error={devices.error} /></div>}
          {devices.data?.length === 0 && <Empty title="No devices" hint="The backend returned an empty inventory." />}
          {devices.data?.length > 0 && (
            <Table minWidth={560}>
              <thead><tr><Th style={{ width: '20%' }}>Device</Th><Th style={{ width: '30%' }}>Address</Th><Th style={{ width: '25%' }}>Model</Th><Th>Status</Th></tr></thead>
              <tbody>
                {devices.data.map(d => (
                  <Row key={d.id} selected={route.id === d.id} onSelect={() => navigate('devices', { id: d.id })}>
                    <Td><span className="font-medium">{d.name}</span></Td>
                    <Td><span className="font-mono text-xs text-muted">{d.host}:{d.port}</span></Td>
                    <Td><span className="text-muted">{d.model}</span></Td>
                    <Td><Chip s={reach(d.reachable)} /></Td>
                  </Row>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </main>

      {selected ? (
        <Drawer title={selected.name} onClose={() => navigate('devices')}>
          <DeviceDetail key={selected.id + String(mock)} device={selected} mock={mock} navigate={navigate} />
        </Drawer>
      ) : (
        <Drawer title="Details">
          <Empty title="Select a device" hint="See its status, running configuration and snapshots." />
        </Drawer>
      )}
    </div>
  )
}

function DeviceDetail({ device, mock, navigate }) {
  const status = usePolling(() => getDeviceStatus(device.id), 5000, [device.id, mock])
  const snaps = usePolling(() => getDeviceSnapshots(device.id), 5000, [device.id, mock])
  const [config, setConfig] = useState(null)
  const [configState, setConfigState] = useState({ loading: false, error: null })
  const [snap, setSnap] = useState({ busy: false, error: null, created: null })

  async function loadConfig() {
    setConfigState({ loading: true, error: null })
    try { setConfig(await getDeviceConfig(device.id)); setConfigState({ loading: false, error: null }) }
    catch (e) { setConfig(null); setConfigState({ loading: false, error: e }) }
  }

  async function takeSnapshot() {
    setSnap({ busy: true, error: null, created: null })
    try { const s = await createSnapshot(device.id); setSnap({ busy: false, error: null, created: s.id }); snaps.refresh() }
    catch (e) { setSnap({ busy: false, error: e, created: null }) }
  }

  return (
    <>
      <div className="flex flex-col gap-2.5">
        <h2 className="text-lg font-semibold text-fg">{device.name}</h2>
        <div>{status.data ? <Chip s={reach(status.data.reachable)} /> : <Chip s={reach(device.reachable)} />}</div>
        <dl className="grid grid-cols-[96px_1fr] gap-y-2.5 text-[13px]">
          <dt className="text-subtle">Address</dt><dd className="font-mono text-xs text-fg">{device.host}:{device.port}</dd>
          <dt className="text-subtle">Model</dt><dd className="text-fg">{device.model}</dd>
          <dt className="text-subtle">Checked</dt><dd className="font-mono text-xs text-fg">{status.data ? dateTime(status.data.checked_at) : '—'}</dd>
        </dl>
        {status.data?.error && <p className="text-xs text-bad">{status.data.error}</p>}
        <ErrorNote error={status.error} />
      </div>

      <div className="flex flex-col gap-2 border-t border-line pt-4">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs text-subtle">Running configuration</p>
          <Button variant="quiet" onClick={loadConfig} disabled={configState.loading} className="h-7 px-2 text-xs">
            <Icon name="refresh" size={13} />{configState.loading ? 'Loading…' : config ? 'Reload' : 'Load'}
          </Button>
        </div>
        <ErrorNote error={configState.error} />
        {config
          ? <><XmlViewer xml={config.xml} maxHeight={260} /><p className="font-mono text-[11px] text-subtle">Retrieved {dateTime(config.retrieved_at)}</p></>
          : !configState.error && <p className="text-[13px] text-muted">Not loaded. Fetching reads the device over NETCONF.</p>}
      </div>

      <div className="flex flex-col gap-2 border-t border-line pt-4">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs text-subtle">Recent snapshots</p>
          <Button variant="quiet" onClick={() => navigate('snapshots', { filter: device.id })} className="h-7 px-2 text-xs">View all</Button>
        </div>
        {snap.created && <p className="text-xs text-ok">Snapshot {snap.created} saved.</p>}
        <ErrorNote error={snap.error || snaps.error} />
        {snaps.data?.length === 0 && <p className="text-[13px] text-muted">No snapshots yet.</p>}
        {snaps.data?.slice(0, 3).map(s => (
          <button key={s.id} onClick={() => navigate('snapshots', { id: s.id, filter: device.id })}
            className="flex cursor-pointer items-center justify-between gap-2 rounded-md border border-line bg-card px-2.5 py-2 text-left hover:bg-hover">
            <span className="font-mono text-xs text-fg">{s.id}</span>
            <span className="font-mono text-[11px] text-subtle">{dateTime(s.created_at)}</span>
          </button>
        ))}
      </div>

      <div className="mt-auto flex gap-2">
        <Button className="flex-1" onClick={takeSnapshot} disabled={snap.busy}>{snap.busy ? 'Saving…' : 'Take snapshot'}</Button>
        <Button variant="primary" className="flex-1" onClick={() => navigate('changes', { mode: 'new', device: device.id })}>New change</Button>
      </div>
    </>
  )
}
