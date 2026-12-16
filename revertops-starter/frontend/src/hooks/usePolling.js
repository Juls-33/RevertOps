import { useCallback, useEffect, useRef, useState } from 'react'

// Calls fetcher() now and every intervalMs (default 5 s, per the API contract).
// - never starts a new request while one is still running (no overlap)
// - stops when the component unmounts
// - refresh() lets you refetch immediately, e.g. after a change request
export function usePolling(fetcher, intervalMs = 5000, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const inFlight = useRef(false)
  const alive = useRef(true)

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(async () => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      const result = await fetcher()
      if (alive.current) { setData(result); setError(null) }
    } catch (e) {
      if (alive.current) setError(e)
    } finally {
      inFlight.current = false
      if (alive.current) setLoading(false)
    }
  }, deps)

  useEffect(() => {
    alive.current = true
    setLoading(true)
    run()
    const id = intervalMs ? setInterval(run, intervalMs) : null
    return () => { alive.current = false; if (id) clearInterval(id) }
  }, [run, intervalMs])

  return { data, error, loading, refresh: run }
}
