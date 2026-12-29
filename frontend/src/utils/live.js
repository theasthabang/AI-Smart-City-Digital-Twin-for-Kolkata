// Pure helpers for the live data stream (no React, so they are easy to test).
// Sensors are kept in a Map keyed by id. A sensor whose data did not change keeps the SAME object,
// so React.memo can skip it.

export const POLL_MS = 5000          // polling interval while the socket is down
export const REFRESH_MS = 5 * 60000 // full reload: real stations are saved by the jobs and never arrive on the socket
export const IDLE_MS = 35000         // no message of ANY type for this long = the connection is dead (the server pings every 15 s)
const BACKOFF_BASE_MS = 1000
const BACKOFF_MAX_MS = 30000

// Wait before reconnect attempt n (1, 2, 3...): 1 s, 2 s, 4 s, 8 s, 16 s, 30 s, 30 s...
export const backoffDelay = (attempt) => Math.min(BACKOFF_BASE_MS * 2 ** (attempt - 1), BACKOFF_MAX_MS)

const time = (s) => (s?.timestamp ? Date.parse(s.timestamp) : -Infinity)

// A full list from GET /sensors/latest. Keeps the existing object when nothing changed, and keeps our
// copy when it is NEWER than the snapshot (a websocket reading can overtake a slow HTTP response).
export function applySnapshot(prev, sensors) {
  const next = new Map()
  for (const s of sensors) {
    const old = prev.get(s.id)
    if (old && (old.timestamp === s.timestamp || time(old) > time(s))) next.set(s.id, old)
    else next.set(s.id, s)
  }
  return next
}

// A websocket batch: [{ sensor_id, aqi, pm25, temperature, timestamp }, ...]. Only sensors we already
// know are updated, and only by a NEWER reading. Returns `prev` itself if nothing changed.
export function applyReadings(prev, readings) {
  let next = prev
  for (const r of readings) {
    const old = (next ?? prev).get(r.sensor_id)
    if (!old || Date.parse(r.timestamp) <= time(old)) continue
    if (next === prev) next = new Map(prev) // copy once, on the first real change
    next.set(r.sensor_id, {
      ...old,
      aqi: r.aqi,
      pm25: r.pm25,
      temperature: r.temperature,
      timestamp: r.timestamp,
    })
  }
  return next
}

export const initialLiveState = {
  sensors: new Map(),
  loaded: false,      // true after the first successful HTTP load
  socket: 'connecting', // connecting (first attempt only) | open | closed
  pollFailures: 0,    // HTTP loads that failed in a row (reset by a success)
  error: null,        // message of the last failed HTTP load
  lastUpdated: null,  // when the DATA last changed (a snapshot or a readings batch)
  lastMessageAt: null, // when ANY message last arrived (pings included): proof that the connection is alive
}

export function liveReducer(state, action) {
  switch (action.type) {
    case 'snapshot':
      return {
        ...state,
        sensors: applySnapshot(state.sensors, action.sensors),
        loaded: true, pollFailures: 0, error: null, lastUpdated: action.at,
      }
    case 'load_failed':
      return { ...state, pollFailures: state.pollFailures + 1, error: action.message }
    case 'readings':
      return { ...state, sensors: applyReadings(state.sensors, action.data), lastUpdated: action.at, lastMessageAt: action.at }
    case 'heartbeat': // a ping (or any message type we don't use): the connection lives, the data did not change
      return { ...state, lastMessageAt: action.at }
    case 'socket_open':
      return { ...state, socket: 'open', lastMessageAt: action.at }
    case 'socket_closed':
      return { ...state, socket: 'closed' }
    default:
      return state
  }
}

// live: socket open | connecting: the very first attempt
// reconnecting: socket down (and polling is working, or has failed only once)
// offline: socket down AND two polls in a row failed, so about 5-10 s with no way to reach the API
export function deriveStatus(state) {
  if (state.socket === 'open') return 'live'
  if (state.socket === 'connecting') return 'connecting'
  return state.pollFailures >= 2 ? 'offline' : 'reconnecting'
}

// The badge must never say "live" while nothing is arriving. The hook closes a silent socket after IDLE_MS, but its
// timer can be late (a sleeping laptop, a background tab), so the badge also checks the clock itself.
export function effectiveStatus(status, lastMessageAt, now) {
  if (status === 'live' && lastMessageAt && now - lastMessageAt.getTime() > IDLE_MS) return 'reconnecting'
  return status
}