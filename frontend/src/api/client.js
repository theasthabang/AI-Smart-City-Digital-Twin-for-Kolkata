import { authHeader } from '../auth/supabase.js'

// Base URLs come from frontend/.env. They fall back to the local backend.
const BASE_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
export const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws/readings'

const TIMEOUT_MS = 8000 // a hung API must not block polling forever

// The API's own words for a refused request (a 422 says which input is wrong), so the screen can show them.
async function explainError(res, path) {
  try {
    const body = await res.json()
    const first = Array.isArray(body.detail) ? body.detail[0]?.msg : body.detail
    if (typeof first === 'string' && first) return `The API refused the inputs: ${first.replace(/^Value error, /, '')}`
  } catch {
    // not JSON: use the plain message below
  }
  return `The API returned an error (${res.status}) for ${path}.`
}

async function request(path, signal, options = {}) {
  const { explainErrors, ...fetchOptions } = options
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
    res = await fetch(`${BASE_URL}${path}`, { ...fetchOptions, signal: controller.signal })
  } catch (err) {
    if (timedOut) throw new Error('The API took too long to respond.')
    if (err.name === 'AbortError') throw err // the caller cancelled on purpose, not a real error
    // fetch only throws on network problems: server down, wrong URL, or CORS blocked.
    throw new Error(`Can't reach the API at ${BASE_URL}.`)
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onCallerAbort)
  }
  if (res.status === 401) throw new Error('Please sign in again.')
  if (res.status === 403) throw new Error('Your account is not allowed to do this.')
  if (!res.ok) throw new Error(explainErrors ? await explainError(res, path) : `The API returned an error (${res.status}) for ${path}.`)
  return res.json()
}

// GET /sensors/latest -> GeoJSON FeatureCollection (coordinates are [lng, lat])
export const getLatest = (signal) => request('/sensors/latest', signal)

// GET /sensors/{id}/history?hours=24 -> [{ timestamp, aqi, pm25, temperature }, ...], oldest first
export const getHistory = (id, hours = 24, signal) =>
  request(`/sensors/${id}/history?hours=${hours}`, signal)

// GET /city/trend -> [{ timestamp, aqi }, ...]: the average of the simulated sensors, oldest first
export const getCityTrend = (signal) => request('/city/trend?hours=24', signal)

// GET /sensors/{id}/forecast -> [{ target_time, aqi_pred, aqi_low, aqi_high, method, made_at }, ...] (empty until a forecast exists)
export const getForecast = (id, signal) => request(`/sensors/${id}/forecast`, signal)

// GET /alerts -> { server_time, alerts: [...] }. Open alerts: active ones that need a look, and acknowledged ones.
export const getAlerts = (signal) => request('/alerts?status=active&status=acknowledged', signal)

// POST /alerts/{id}/acknowledge -> the alert, now with status "acknowledged"
export const acknowledgeAlert = async (id, signal) =>
  request(`/alerts/${id}/acknowledge`, signal, { method: 'POST', headers: await authHeader() })

// Admin only: the health summary and the newest audit log rows.
export const getAdminOverview = async (signal) => request('/admin/overview', signal, { headers: await authHeader() })
export const getAuditLog = async (signal) => request('/admin/audit?limit=100', signal, { headers: await authHeader() })

// POST /simulate -> an ESTIMATE of the waits at one junction, for the current and a new signal plan. No database is used.
export const simulate = async (body, signal) =>
  request('/simulate', signal, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(await authHeader()) },
    body: JSON.stringify(body),
    explainErrors: true,
  })