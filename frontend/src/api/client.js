// Base URLs come from frontend/.env. They fall back to the local backend.
const BASE_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
export const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws/readings'

const TIMEOUT_MS = 8000 // a hung API must not block polling forever

async function request(path, signal) {
  // One controller that stops the request when EITHER the caller cancels OR the timeout fires.
  const controller = new AbortController()
  const onCallerAbort = () => controller.abort()
  signal?.addEventListener('abort', onCallerAbort)
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, TIMEOUT_MS)

  let res
  try {
    res = await fetch(`${BASE_URL}${path}`, { signal: controller.signal })
  } catch (err) {
    if (timedOut) throw new Error('The API took too long to respond.')
    if (err.name === 'AbortError') throw err // the caller cancelled on purpose, not a real error
    // fetch only throws on network problems: server down, wrong URL, or CORS blocked.
    throw new Error(`Can't reach the API at ${BASE_URL}.`)
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onCallerAbort)
  }
  if (!res.ok) throw new Error(`The API returned an error (${res.status}) for ${path}.`)
  return res.json()
}

// GET /sensors/latest -> GeoJSON FeatureCollection (coordinates are [lng, lat])
export const getLatest = (signal) => request('/sensors/latest', signal)

// GET /sensors/{id}/history?hours=24 -> [{ timestamp, aqi, pm25, temperature }, ...], oldest first
export const getHistory = (id, hours = 24, signal) =>
  request(`/sensors/${id}/history?hours=${hours}`, signal)