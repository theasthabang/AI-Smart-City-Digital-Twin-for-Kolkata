import { useEffect, useMemo, useReducer } from 'react'
import { WS_URL, getLatest } from '../api/client.js'
import { featureToSensor } from '../utils/geo.js'
import { POLL_MS, backoffDelay, deriveStatus, initialLiveState, liveReducer } from '../utils/live.js'

// Live sensor data: load /sensors/latest once, then keep it fresh from the websocket.
// While the socket is down, poll /sensors/latest every 5 s and reconnect with exponential backoff.
//
// Returns { sensors, status, lastUpdated, loading, error }
//   sensors: array (null until the first load); unchanged sensors keep the same object
//   status:  "connecting" | "live" | "reconnecting" | "offline"
export function useLiveSensors() {
  const [state, dispatch] = useReducer(liveReducer, initialLiveState)

  useEffect(() => {
    let disposed = false
    let socket = null
    let attempt = 0 // failed connection attempts in a row
    let inFlight = false
    let startTimer = null
    let reconnectTimer = null
    let pollTimer = null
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

    function connect() {
      if (disposed) return
      const ws = new WebSocket(WS_URL)
      socket = ws

      ws.onmessage = (event) => {
        let msg
        try {
          msg = JSON.parse(event.data)
        } catch {
          return // ignore anything that is not JSON
        }
        if (msg.type === 'hello') {
          attempt = 0
          stopPolling() // the socket works again, so polling is no longer needed
          dispatch({ type: 'socket_open' })
          load() // one refresh, to fill any gap while we were disconnected
        } else if (msg.type === 'readings' && Array.isArray(msg.data)) {
          dispatch({ type: 'readings', data: msg.data, at: new Date() })
        }
      }
      ws.onerror = () => {} // an error is always followed by close, which handles it
      ws.onclose = () => {
        if (disposed || socket !== ws) return
        socket = null
        attempt += 1
        dispatch({ type: 'socket_closed' })
        startPolling()
        reconnectTimer = setTimeout(connect, backoffDelay(attempt))
      }
    }

    // Deferred by one tick: in React StrictMode (development) this effect runs, is cleaned up and runs
    // again straight away. The first run's timer is cleared before it fires, so only ONE socket is made.
    startTimer = setTimeout(async () => {
      await load() // HTTP first, then the websocket
      connect()
    }, 0)

    return () => {
      disposed = true
      controller.abort()
      clearTimeout(startTimer)
      clearTimeout(reconnectTimer)
      stopPolling()
      if (socket) {
        socket.onmessage = socket.onclose = socket.onerror = null
        socket.close()
        socket = null
      }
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
    loading: !state.loaded && state.pollFailures === 0,
    error: state.error,
  }
}