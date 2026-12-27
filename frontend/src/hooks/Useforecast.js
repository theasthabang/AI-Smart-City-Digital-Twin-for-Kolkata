import { useEffect, useState } from 'react'
import { getForecast } from '../api/client.js'

const POLL_MS = 30_000 // the backend makes a new forecast every few minutes; looking every 30 s is plenty

// The newest forecast of one sensor, refreshed every 30 s while a sensor is selected (id = null: do nothing).
// data: [] when the backend has not made a forecast for this sensor yet | null until the first answer.
export function useForecast(sensorId, intervalMs = POLL_MS) {
  const [state, setState] = useState({ data: null, loading: false, error: null })

  useEffect(() => {
    if (sensorId == null) {
      setState({ data: null, loading: false, error: null })
      return
    }
    let disposed = false
    let inFlight = false // never stack requests if the API is slow
    const controller = new AbortController()
    setState({ data: null, loading: true, error: null })

    async function load() {
      if (inFlight) return
      inFlight = true
      try {
        const rows = await getForecast(sensorId, controller.signal)
        if (!Array.isArray(rows)) throw new Error('Unexpected response from the API.')
        if (!disposed) setState({ data: rows, loading: false, error: null })
      } catch (err) {
        // Keep the old forecast on screen; just record the error.
        if (!disposed && err.name !== 'AbortError') setState((prev) => ({ data: prev.data, loading: false, error: err.message }))
      } finally {
        inFlight = false
      }
    }

    load()
    const id = setInterval(load, intervalMs)
    return () => {
      disposed = true
      controller.abort()
      clearInterval(id)
    }
  }, [sensorId, intervalMs])

  return state
}