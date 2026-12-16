import { useEffect, useState } from 'react'
import Sidebar from './components/Sidebar'
import Topbar from './components/Topbar'
import Overview from './pages/Overview'
import Devices from './pages/Devices'
import ChangeRequests from './pages/ChangeRequests'
import Snapshots from './pages/Snapshots'
import AuditLog from './pages/AuditLog'
import { isMockMode, setMockMode } from './api/client'

const load = (key, fallback) => { try { return localStorage.getItem(key) ?? fallback } catch { return fallback } }
const save = (key, value) => { try { localStorage.setItem(key, value) } catch { /* ignore */ } }

export default function App() {
  // route = which page is open, plus optional selected id / mode / filter
  const [route, setRoute] = useState({ page: 'overview' })
  const [mock, setMock] = useState(isMockMode())
  const [theme, setTheme] = useState(() => load('revertops-theme', 'dark'))
  const [collapsed, setCollapsed] = useState(() => load('revertops-sidebar', 'open') === 'collapsed')
  const [operator, setOperator] = useState(() => load('revertops-operator', ''))

  useEffect(() => { save('revertops-theme', theme); document.documentElement.style.background = theme === 'dark' ? '#09090b' : '#fafafa' }, [theme])
  useEffect(() => { save('revertops-sidebar', collapsed ? 'collapsed' : 'open') }, [collapsed])

  const navigate = (page, extra = {}) => setRoute({ page, ...extra })
  const toggleMock = (on) => { setMockMode(on); setMock(on) }
  const rememberOperator = (name) => { setOperator(name); save('revertops-operator', name) }

  const pageProps = { route, navigate, mock }
  return (
    <div className={`${theme} flex min-h-screen flex-col bg-bg font-sans text-sm text-fg antialiased md:flex-row`}>
      <Sidebar route={route} navigate={navigate} collapsed={collapsed} onToggleCollapsed={() => setCollapsed(c => !c)}
        theme={theme} onToggleTheme={() => setTheme(t => (t === 'dark' ? 'light' : 'dark'))}
        mock={mock} onToggleMock={toggleMock} operator={operator} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar route={route} navigate={navigate} mock={mock} />
        {route.page === 'overview' && <Overview {...pageProps} />}
        {route.page === 'devices' && <Devices {...pageProps} />}
        {route.page === 'changes' && <ChangeRequests {...pageProps} operator={operator} onOperator={rememberOperator} />}
        {route.page === 'snapshots' && <Snapshots {...pageProps} />}
        {route.page === 'audit' && <AuditLog {...pageProps} />}
      </div>
    </div>
  )
}
