import { useCallback, useEffect, useRef, useState } from 'react'

// Calls fetcher() now and every intervalMs (default 5 s, per the API contract).
// - never starts a new request while one is still running (no overlap)
// - stops when the component unmounts
// - when deps change (e.g. mock <-> live), old data is cleared so stale data is never shown
// - refresh() lets you refetch immediately, e.g. after a change request
export function usePolling(fetcher, intervalMs = 5000, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const inFlight = useRef(false)
  const generation = useRef(0) // bumps on deps change/unmount; old responses are ignored

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(async () => {
    if (inFlight.current) return
    inFlight.current = true
    const gen = generation.current
    try {
      const result = await fetcher()
      if (gen === generation.current) { setData(result); setError(null) }
    } catch (e) {
      if (gen === generation.current) { setData(null); setError(e) }
    } finally {
      if (gen === generation.current) {
        inFlight.current = false
        setLoading(false)
      }
    }
  }, deps)

  useEffect(() => {
    generation.current += 1
    inFlight.current = false
    setData(null)
    setError(null)
    setLoading(true)
    run()
    const id = intervalMs ? setInterval(run, intervalMs) : null
    return () => { generation.current += 1; if (id) clearInterval(id) }
  }, [run, intervalMs])

  return { data, error, loading, refresh: run }
}
