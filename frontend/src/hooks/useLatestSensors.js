import { useEffect, useState } from 'react'
import { getLatest } from '../api/client.js'
import { featureToSensor } from '../utils/geo.js'

// Fetches /sensors/latest now and then every `intervalMs`.
// data: array of sensors (null until the first success) | loading: true until the first response
// error: message of the most recent failure (cleared on the next success) | lastUpdated: Date of last success
export function useLatestSensors(intervalMs = 5000) {
  const [state, setState] = useState({ data: null, loading: true, error: null, lastUpdated: null })

  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()

    async function load() {
      try {
        const geojson = await getLatest(controller.signal)
        if (cancelled) return
        setState({
          data: geojson.features.map(featureToSensor),
          loading: false,
          error: null,
          lastUpdated: new Date(),
        })
      } catch (err) {
        if (cancelled || err.name === 'AbortError') return
        // Keep the old data on screen; just record the error.
        setState((prev) => ({ ...prev, loading: false, error: err.message }))
      }
    }

    load()
    const id = setInterval(load, intervalMs)
    return () => {
      cancelled = true
      controller.abort()
      clearInterval(id)
    }
  }, [intervalMs])

  return state
}