import { useCallback, useEffect, useRef, useState } from 'react'
import { acknowledgeAlert, getAlerts } from '../api/client.js'
import { serverNow, syncClock } from '../utils/time.js'

const POLL_MS = 30_000

// Open alerts (active and acknowledged), refreshed every 30 s. Every answer carries server_time, which keeps the
// shared clock (utils/time.js) right, so "3 minutes ago" is on the server's clock.
// Returns { alerts, loading, error, lastUpdated, acknowledge, pendingIds, ackError }
//   alerts: array (null until the first answer) | acknowledge(id): resolves when the server has answered
export function useAlerts(intervalMs = POLL_MS) {
  const [state, setState] = useState({ alerts: null, loading: true, error: null, lastUpdated: null })
  const [pendingIds, setPendingIds] = useState([])
  const [ackError, setAckError] = useState(null)
  const loadRef = useRef(null)

  useEffect(() => {
    let disposed = false
    let inFlight = false
    const controller = new AbortController()

    async function load() {
      if (inFlight) return
      inFlight = true
      try {
        const body = await getAlerts(controller.signal)
        if (!body || !Array.isArray(body.alerts)) throw new Error('Unexpected response from the API.')
        if (disposed) return
        syncClock(body.server_time)
        setState({ alerts: body.alerts, loading: false, error: null, lastUpdated: new Date(serverNow()) })
      } catch (err) {
        // Keep the old alerts on screen; just record the error.
        if (!disposed && err.name !== 'AbortError') setState((prev) => ({ ...prev, loading: false, error: err.message }))
      } finally {
        inFlight = false
      }
    }

    loadRef.current = load
    load()
    const id = setInterval(load, intervalMs)
    return () => {
      disposed = true
      controller.abort()
      clearInterval(id)
    }
  }, [intervalMs])

  const acknowledge = useCallback(async (id) => {
    setAckError(null)
    setPendingIds((ids) => [...ids, id])
    try {
      const updated = await acknowledgeAlert(id)
      setState((prev) => ({ ...prev, alerts: prev.alerts?.map((a) => (a.id === id ? updated : a)) ?? prev.alerts }))
    } catch (err) {
      setAckError(`Couldn't acknowledge the alert. ${err.message}`)
      loadRef.current?.() // it may have been resolved in the meantime: show the truth
    } finally {
      setPendingIds((ids) => ids.filter((x) => x !== id))
    }
  }, [])

  return { ...state, acknowledge, pendingIds, ackError }
}