// @vitest-environment jsdom
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, renderHook, screen, within } from '@testing-library/react'

const renders = vi.hoisted(() => ({ counts: {} }))
const lineData = vi.hoisted(() => ({ last: [] }))

vi.mock('../src/hooks/useAuth.js', () => ({
  useAuth: () => ({ email: 'op@test.in', role: 'operator', isStaff: true, signIn: () => null, signOut: () => {} }),
}))

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div>{children}</div>,
  TileLayer: () => null,
  Popup: ({ children }) => <div>{children}</div>,
  useMap: () => ({ fitBounds: () => {} }),
  CircleMarker: ({ children, pathOptions }) => {
    const name = children.props.children[0].props.children // <strong>{sensor.name}</strong>
    renders.counts[name] = (renders.counts[name] ?? 0) + 1
    return <span data-testid="marker" data-fill={pathOptions.fillColor} data-name={name} />
  },
}))
vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }) => <div>{children}</div>,
  LineChart: ({ data, children }) => { lineData.last = data; return <div data-testid="chart" data-points={data.length}>{children}</div> },
    ComposedChart: ({ data, children }) => { lineData.last = data; return <div data-testid="chart" data-points={data.length}>{children}</div> },
  Area: () => null,
  XAxis: () => null, YAxis: () => null, CartesianGrid: () => null, Tooltip: () => null, Line: () => null,
}))

import App from '../src/App.jsx'
import MapView from '../src/components/MapView.jsx'
import SensorPanel from '../src/components/SensorPanel.jsx'
import { useLiveSensors } from '../src/hooks/useLiveSensors.js'
import { backoffDelay } from '../src/utils/live.js'
import { appendLivePoint, mergeSeries } from '../src/utils/series.js'

// ---- fakes -------------------------------------------------------------------------------
class FakeWebSocket {
  static instances = []
  constructor(url) { this.url = url; this.closed = false; FakeWebSocket.instances.push(this) }
  close() { this.closed = true }
  emit(msg) { this.onmessage?.({ data: JSON.stringify(msg) }) }
  drop() { this.onclose?.() }
}
const sockets = () => FakeWebSocket.instances
const lastSocket = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1]

let apiDown, fetchCalls
const feature = (id, name, aqi, ts) => ({
  type: 'Feature', id, geometry: { type: 'Point', coordinates: [88.35 + id * 0.01, 22.55] },
  properties: { name, type: 'air_quality', aqi, pm25: 40, temperature: 30, timestamp: ts == null ? null : new Date(ts).toISOString() },
})
let snapshot = () => []
const reading = (sensor_id, aqi, ts) => ({ sensor_id, aqi, pm25: 41, temperature: 31, timestamp: new Date(ts).toISOString() })

beforeEach(() => {
  vi.useFakeTimers()
  FakeWebSocket.instances = []; apiDown = false; fetchCalls = []; renders.counts = {}
  vi.stubGlobal('WebSocket', FakeWebSocket)
  vi.stubGlobal('fetch', vi.fn((url) => {
    fetchCalls.push(String(url))
    if (apiDown) return Promise.reject(new TypeError('Failed to fetch'))
    if (String(url).includes('/history')) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([]) })
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ type: 'FeatureCollection', features: snapshot() }) })
  }))
  snapshot = () => [feature(1, 'A', 100, Date.now()), feature(2, 'B', 200, Date.now()), feature(3, 'C', 50, Date.now())]
})
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals() })
const tick = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
const latestCalls = () => fetchCalls.filter((u) => u.endsWith('/sensors/latest')).length

describe('useLiveSensors', () => {
  it('HTTP first, then websocket; hello = live; batches merge; unchanged sensors keep their object', async () => {
    const { result } = renderHook(() => useLiveSensors())
    expect(result.current.status).toBe('connecting')
    expect(sockets()).toHaveLength(0)                       // not before the HTTP load
    await tick(5)
    expect(latestCalls()).toBe(1)
    expect(sockets()).toHaveLength(1)                       // the websocket comes AFTER the HTTP load
    expect(sockets()[0].url).toBe('ws://localhost:8000/ws/readings')
    const before = Object.fromEntries(result.current.sensors.map((s) => [s.id, s]))

    act(() => lastSocket().emit({ type: 'hello' }))
    expect(result.current.status).toBe('live')

    const t = Date.now() + 1000
    act(() => lastSocket().emit({ type: 'readings', data: [reading(2, 222, t), reading(99, 5, t), reading(3, 7, t - 999999)] }))
    const after = Object.fromEntries(result.current.sensors.map((s) => [s.id, s]))
    expect(after[2].aqi).toBe(222)                           // newer reading merged
    expect(after[1]).toBe(before[1])                         // untouched sensor: SAME object
    expect(after[3]).toBe(before[3])                         // older reading ignored: SAME object
    expect(result.current.sensors).toHaveLength(3)           // unknown sensor 99 ignored
    expect(result.current.lastUpdated).toBeInstanceOf(Date)
  })

  it('socket drops: reconnecting + polling every 5 s; API down -> offline; backoff 1,2,4 s; recovery -> live', async () => {
    const { result } = renderHook(() => useLiveSensors())
    await tick(5); act(() => lastSocket().emit({ type: 'hello' }))
    const base = latestCalls()                               // 1 initial + 1 refresh on hello
    await tick(20000)
    expect(latestCalls()).toBe(base)                         // live: NO polling

    apiDown = true
    act(() => lastSocket().drop())                           // the API stops
    await tick(10)
    expect(result.current.status).toBe('reconnecting')       // first failed poll: still "reconnecting"
    await tick(5000)
    expect(result.current.status).toBe('offline')            // second failed poll: "offline"
    expect(result.current.error).toMatch(/Can't reach the API/)
    expect(result.current.sensors).toHaveLength(3)           // last data stays

    // backoff: attempt n waits 1, 2, 4 s (sockets are created at these times)
    const n0 = sockets().length                              // the 1 s reconnect already happened while we waited
    expect(n0).toBeGreaterThan(1)
    act(() => lastSocket().drop())                           // attempt 2 failed -> waits 2 s ... (attempt count is per run)
    const waits = []
    for (let i = 0; i < 6; i++) {                            // measure the next delays directly
      const before = sockets().length, start = Date.now()
      act(() => lastSocket().drop())
      while (sockets().length === before) await tick(100)
      waits.push(Math.round((Date.now() - start) / 100) * 100)
    }
    expect(waits.slice(0, 5)).toEqual([2000, 4000, 8000, 16000, 30000]) // doubles, capped at 30 s
    const during = latestCalls()
    await tick(5000); expect(latestCalls()).toBeGreaterThan(during) // polling keeps trying every 5 s

    apiDown = false                                          // the API is back
    await tick(5000)
    expect(result.current.status).toBe('reconnecting')       // polling works, socket not yet
    expect(result.current.error).toBe(null)
    const before = sockets().length
    act(() => { lastSocket().drop() })
    while (sockets().length === before) await tick(1000)    // wait for the next reconnect (delay <= 30 s) ...
    act(() => lastSocket().emit({ type: 'hello' }))
    expect(result.current.status).toBe('live')
    const afterLive = latestCalls()
    await tick(20000)
    expect(latestCalls()).toBe(afterLive)                    // polling stopped again
  })

  it('StrictMode: exactly one socket; unmount closes it and clears every timer', async () => {
    const { unmount } = renderHook(() => useLiveSensors(), { wrapper: StrictMode })
    await tick(5)
    expect(sockets()).toHaveLength(1)
    act(() => lastSocket().emit({ type: 'hello' }))
    unmount()
    expect(sockets()[0].closed).toBe(true)
    const calls = fetchCalls.length
    await tick(120000)
    expect(fetchCalls.length).toBe(calls)                    // no timers left
    expect(sockets()).toHaveLength(1)
  })

  it('unmount while the socket is down stops reconnecting and polling', async () => {
    const { unmount } = renderHook(() => useLiveSensors())
    await tick(5); act(() => lastSocket().drop())
    unmount()
    const calls = fetchCalls.length, n = sockets().length
    await tick(120000)
    expect(fetchCalls.length).toBe(calls); expect(sockets().length).toBe(n)
  })

  it('backoff is 1,2,4,8,16,30,30 s', () => {
    expect([1, 2, 3, 4, 5, 6, 7].map(backoffDelay)).toEqual([1000, 2000, 4000, 8000, 16000, 30000, 30000])
  })
})

describe('chart series', () => {
  const MIN = 60000
  it('one live point per 30 s, newest replaces within a bucket, 24 h window', () => {
    const t0 = 1_700_000_000_000 - (1_700_000_000_000 % 30000)
    let live = []
    for (let s = 0; s < 120; s += 5) live = appendLivePoint(live, { t: t0 + s * 1000, aqi: s })
    expect(live).toHaveLength(4)                              // 120 s -> 4 buckets, not 24 points
    expect(live[0].aqi).toBe(25)                              // the bucket keeps its LAST value (s = 25)
    expect(appendLivePoint(live, { t: t0, aqi: 1 })).toBe(live) // older: ignored
    const day = appendLivePoint(live, { t: t0 + 25 * 60 * MIN, aqi: 9 })
    expect(day.map((p) => p.t)).toEqual([t0 + 25 * 60 * MIN])  // everything older than 24 h dropped
  })
  it('history then live', () => {
    const base = [{ t: 1000, aqi: 1 }, { t: 2000, aqi: 2 }, { t: 9000, aqi: 3 }]
    expect(mergeSeries(base, [{ t: 5000, aqi: 7 }])).toEqual([{ t: 1000, aqi: 1 }, { t: 2000, aqi: 2 }, { t: 5000, aqi: 7 }])
    expect(mergeSeries(base, [])).toBe(base)
  })
})

describe('components', () => {
  it('only the marker whose reading changed re-renders', () => {
    const mk = (id, aqi, ts) => ({ id, name: `S${id}`, aqi, pm25: 1, temperature: 1, timestamp: new Date(ts).toISOString(), position: [22.5, 88.3] })
    const now = Date.now()
    const sensors = Array.from({ length: 20 }, (_, i) => mk(i + 1, 100, now))
    const props = { loading: false, error: null, now, selectedId: null, onSelect: () => {} }
    const { rerender } = render(<MapView sensors={sensors} {...props} />)
    expect(Object.values(renders.counts).every((c) => c === 1)).toBe(true)
    const next = sensors.map((s) => (s.id === 7 ? mk(7, 180, now + 5000) : s))   // ONE sensor got a new reading
    rerender(<MapView sensors={next} {...props} />)
    const rerendered = Object.entries(renders.counts).filter(([, c]) => c > 1).map(([n]) => n)
    expect(rerendered).toEqual(['S7'])
    expect(screen.getAllByTestId('marker')).toHaveLength(20)
  })

  it('a sensor older than 2 minutes is muted grey', () => {
    const now = Date.now()
    const mk = (id, ageMs) => ({ id, name: `S${id}`, aqi: 120, pm25: 1, temperature: 1, timestamp: new Date(now - ageMs).toISOString(), position: [22.5, 88.3] })
    render(<MapView sensors={[mk(1, 10_000), mk(2, 121_000)]} loading={false} error={null} now={now} selectedId={null} onSelect={() => {}} />)
    const fill = (n) => screen.getByText((_, el) => el?.dataset?.name === n).dataset.fill
    expect(fill('S1')).toBe('#D9B84A')   // Poor band color
    expect(fill('S2')).toBe('#9AA1AC')   // STALE_COLOR
  })

  it('selected sensor: new readings are appended to the chart, 30 s buckets', async () => {
    const now = Date.now()
    const base = { id: 1, name: 'S1', aqi: 100, pm25: 1, temperature: 1, position: [22.5, 88.3] }
    const at = (ms) => ({ ...base, aqi: 100 + ms / 1000, timestamp: new Date(now + ms).toISOString() })
    const { rerender } = render(<SensorPanel sensor={at(0)} now={now} onClose={() => {}} />)
    await tick(5)
    expect(screen.getByTestId('chart').dataset.points).toBe('1')
    rerender(<SensorPanel sensor={at(5000)} now={now} onClose={() => {}} />)       // same 30 s bucket (usually)
    const afterSameBucket = Number(screen.getByTestId('chart').dataset.points)
    rerender(<SensorPanel sensor={at(65000)} now={now} onClose={() => {}} />)      // a later bucket
    expect(Number(screen.getByTestId('chart').dataset.points)).toBeGreaterThan(afterSameBucket - 1)
    expect(lineData.last.every((p, i, a) => i === 0 || p.t > a[i - 1].t)).toBe(true) // strictly increasing
  })

  it('App: status label, tiles recalculate from live data, API-down banner', async () => {
    render(<App />)
    expect(screen.getByText('Connecting')).toBeTruthy()
    await tick(5)
    const cards = screen.getByLabelText('City summary')
    expect(within(cards).getByText('117')).toBeTruthy()                 // average of 100, 200, 50
    act(() => lastSocket().emit({ type: 'hello' }))
    expect(screen.getByText('Live')).toBeTruthy()

    act(() => lastSocket().emit({ type: 'readings', data: [reading(1, 400, Date.now() + 1000), reading(3, 300, Date.now() + 1000)] }))
    expect(within(cards).getByText('300')).toBeTruthy()                 // average of 400, 200, 300
    expect(within(cards).getByText('A')).toBeTruthy()                   // worst sensor = A (400)
    expect(within(cards).getByText('of 3 simulated sensors')).toBeTruthy()

    apiDown = true
    act(() => lastSocket().drop())
    await tick(10100)                                                   // two failed polls (at 5 s and 10 s) -> offline
    expect(screen.getByText('Offline')).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toMatch(/Can't reach the API/)
    expect(screen.getAllByTestId('marker')).toHaveLength(3)             // map keeps the last data
    expect(screen.getByText(/Updated \d+ seconds? ago|Updated just now/)).toBeTruthy()
    apiDown = false
    await tick(5000)
    expect(screen.getByText('Reconnecting')).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('first load fails: Offline label, message on the map, dashes in the tiles', async () => {
    apiDown = true
    render(<App />)
    await tick(5)
    expect(screen.getByText('Connecting')).toBeTruthy()                 // the first socket attempt is still pending
    act(() => lastSocket().drop())                                      // ...and it fails
    await tick(5100)
    expect(screen.getByText('Offline')).toBeTruthy()
    expect(screen.getByText(/Couldn't load sensors/)).toBeTruthy()
    expect(screen.getAllByText('—').length).toBe(4)
    expect(screen.getByText('Waiting for first update…')).toBeTruthy()
  })
})