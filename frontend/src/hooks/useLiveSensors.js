import { useEffect, useMemo, useReducer } from 'react'
import { WS_URL, getLatest } from '../api/client.js'
import { featureToSensor } from '../utils/geo.js'
import { IDLE_MS, POLL_MS, REFRESH_MS, backoffDelay, deriveStatus, initialLiveState, liveReducer } from '../utils/live.js'

// Live sensor data: load /sensors/latest once, then keep it fresh from the websocket.
// While the socket is down, poll /sensors/latest every 5 s and reconnect with exponential backoff.
// A socket that goes silent (Wi-Fi change, laptop sleep) is detected and replaced, see the idle timer below.
//
// Returns { sensors, status, lastUpdated, lastMessageAt, loading, error }
//   sensors: array (null until the first load); unchanged sensors keep the same object
//   status:  "connecting" | "live" | "reconnecting" | "offline"
export function useLiveSensors() {
  const [state, dispatch] = useReducer(liveReducer, initialLiveState)

  useEffect(() => {
    let disposed = false
    let started = false // true once the first HTTP load is done and the first socket was created
    let socket = null
    let attempt = 0 // failed connection attempts in a row
    let lastMessageAt = 0
    let inFlight = false
    let startTimer = null
    let reconnectTimer = null
    let pollTimer = null
    let idleTimer = null
    let refreshTimer = null
    const controller = new AbortController() // cancels any HTTP request still running on cleanup

    async function load() {
      if (inFlight) return // never stack requests if the API is slow
      inFlight = true
      try {
        const geojson = await getLatest(controller.signal)
        if (!disposed) dispatch({ type: 'snapshot', sensors: geojson.features.map(featureToSensor), at: new Date() })
      } catch (err) {
        if (!disposed && err.name !== 'AbortError') dispatch({ type: 'load_failed', message: err.message })
      } finally {
        inFlight = false
      }
    }

    function startPolling() {
      if (pollTimer) return
      load()
      pollTimer = setInterval(load, POLL_MS)
    }
    function stopPolling() {
      clearInterval(pollTimer)
      pollTimer = null
    }

    // ---- the socket ----
    // Idle timer: re-armed by EVERY message (hello, readings, ping, anything). If it ever runs out, the connection
    // is treated as dead. This is what catches a half-open connection, which never fires "close" on its own.
    function armIdleTimer() {
      clearTimeout(idleTimer)
      idleTimer = setTimeout(onIdle, IDLE_MS)
    }

    function teardown() { // drop the current socket without a trace: no handler of it can fire any more
      clearTimeout(idleTimer)
      if (socket) {
        socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null
        socket.close()
        socket = null
      }
    }

    function lost() { // the socket is gone (closed by the network, or silent for too long)
      teardown()
      attempt += 1
      dispatch({ type: 'socket_closed' }) // the badge leaves "Live" at once
      startPolling()                      // data keeps flowing over HTTP
      clearTimeout(reconnectTimer)
      reconnectTimer = setTimeout(connect, backoffDelay(attempt)) // 1 s, 2 s, 4 s ... 30 s
    }

    function onIdle() {
      if (!disposed && socket) lost()
    }

    function connect() {
      if (disposed) return
      teardown() // there is never more than one socket
      clearTimeout(reconnectTimer)
      const ws = new WebSocket(WS_URL)
      socket = ws
      lastMessageAt = Date.now()
      armIdleTimer() // also covers a handshake that never completes

      ws.onmessage = (event) => {
        lastMessageAt = Date.now()
        armIdleTimer()
        const at = new Date()
        let msg
        try {
          msg = JSON.parse(event.data)
        } catch {
          dispatch({ type: 'heartbeat', at }) // not JSON, but it still proves the connection is alive
          return
        }
        if (msg.type === 'hello') {
          attempt = 0
          stopPolling() // the socket works again, so polling is no longer needed
          dispatch({ type: 'socket_open', at })
          load() // one refresh, to fill any gap while we were disconnected
        } else if (msg.type === 'readings' && Array.isArray(msg.data)) {
          dispatch({ type: 'readings', data: msg.data, at })
        } else {
          dispatch({ type: 'heartbeat', at }) // "ping", and any message type added later
        }
      }
      ws.onerror = () => {} // an error is always followed by close, which handles it
      ws.onclose = () => {
        if (socket === ws) lost()
      }
    }

    // Replace the socket right now: the browser came back online, or the tab woke up.
    function reconnectNow() {
      if (disposed || !started) return // before the first load, the start timer creates the (one) socket
      attempt = 0 // begin the backoff from 1 s again
      teardown()
      dispatch({ type: 'socket_closed' }) // never show "Live" while the socket is being replaced
      startPolling()
      connect()
    }

    function onOnline() {
      reconnectNow() // the old socket is probably dead: the network it was using is gone
    }
    function onVisibilityChange() {
      if (document.visibilityState !== 'visible' || disposed || !started) return
      // Visible again. Leave a healthy socket alone; replace one that is missing or has been silent too long.
      if (!socket || Date.now() - lastMessageAt > IDLE_MS) reconnectNow()
    }

    window.addEventListener('online', onOnline)
    document.addEventListener('visibilitychange', onVisibilityChange)

    // Deferred by one tick: in React StrictMode (development) this effect runs, is cleaned up and runs
    // again straight away. The first run's timer is cleared before it fires, so only ONE socket is made.
    startTimer = setTimeout(async () => {
      await load() // HTTP first, then the websocket
      if (disposed) return
      started = true
      connect()
      refreshTimer = setInterval(load, REFRESH_MS)
    }, 0)

    return () => {
      disposed = true
      controller.abort()
      clearTimeout(startTimer)
      clearTimeout(reconnectTimer)
      clearTimeout(idleTimer)
      clearInterval(refreshTimer)
      stopPolling()
      teardown()
      window.removeEventListener('online', onOnline)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [])

  const sensors = useMemo(
    () => (state.loaded ? Array.from(state.sensors.values()) : null),
    [state.sensors, state.loaded],
  )

  return {
    sensors,
    status: deriveStatus(state),
    lastUpdated: state.lastUpdated,
    lastMessageAt: state.lastMessageAt,
    loading: !state.loaded && state.pollFailures === 0,
    error: state.error,
  }
}