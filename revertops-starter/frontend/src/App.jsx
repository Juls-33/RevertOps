import { useState } from 'react'
import Header from './components/Header'
import Overview from './pages/Overview'
import Devices from './pages/Devices'
import ChangeRequest from './pages/ChangeRequest'
import History from './pages/History'
import { isMockMode, setMockMode } from './api/client'

export default function App() {
  const [page, setPage] = useState('overview')
  const [mock, setMock] = useState(isMockMode())

  function toggleMock(on) {
    setMockMode(on)
    setMock(on)
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <Header page={page} onNavigate={setPage} mock={mock} onToggleMock={toggleMock} />
      <main className="mx-auto max-w-6xl p-4 md:p-6">
        {page === 'overview' && <Overview mock={mock} />}
        {page === 'devices' && <Devices mock={mock} />}
        {page === 'change' && <ChangeRequest mock={mock} />}
        {page === 'history' && <History mock={mock} />}
      </main>
    </div>
  )
}
