import { useEffect, useState } from 'react'
import { getCityTrend } from '../api/client.js'

const EVERY_MS = 5 * 60000

// The city's last 24 hours. An extra: if it cannot be loaded, the rest of the dashboard is not affected.
export function useCityTrend() {
  const [points, setPoints] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    const load = () => getCityTrend(controller.signal)
      .then((rows) => setPoints(Array.isArray(rows) ? rows : []))
      .catch(() => setPoints((old) => old ?? []))
    load()
    const id = setInterval(load, EVERY_MS)
    return () => { clearInterval(id); controller.abort() }
  }, [])
  return points
}
