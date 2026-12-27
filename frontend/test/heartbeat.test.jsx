// @vitest-environment jsdom
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, renderHook, screen } from '@testing-library/react'

import StatusBar from '../src/components/StatusBar.jsx'
import { useLiveSensors } from '../src/hooks/useLiveSensors.js'

class FakeWebSocket {
  static instances = []
  constructor(url) { this.url = url; this.closed = false; FakeWebSocket.instances.push(this) }
  close() { this.closed = true }
  emit(msg) { this.onmessage?.({ data: typeof msg === 'string' ? msg : JSON.stringify(msg) }) }
  drop() { this.onclose?.() }
}
const sockets = () => FakeWebSocket.instances
const last = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1]
let fetchCalls
const latestCalls = () => fetchCalls.filter((u) => u.endsWith('/sensors/latest')).length
const tick = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
const hello = () => act(() => last().emit({ type: 'hello' }))
const online = () => act(() => { window.dispatchEvent(new Event('online')) })
const visibility = (state) => {
  Object.defineProperty(document, 'visibilityState', { value: state, configurable: true })
  act(() => { document.dispatchEvent(new Event('visibilitychange')) })
}

beforeEach(() => {
  vi.useFakeTimers()
  FakeWebSocket.instances = []; fetchCalls = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
  vi.stubGlobal('fetch', vi.fn((url) => {
    fetchCalls.push(String(url))
    const ts = new Date(Date.now()).toISOString()
    const f = (id) => ({ type: 'Feature', id, geometry: { type: 'Point', coordinates: [88.4, 22.5] },
      properties: { name: `S${id}`, type: 'air_quality', aqi: 100, pm25: 40, temperature: 30, timestamp: ts } })
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ type: 'FeatureCollection', features: [f(1), f(2)] }) })
  }))
})
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); visibility('visible') })

async function live() {
  const hook = renderHook(() => useLiveSensors())
  await tick(5)
  hello()
  return hook
}

describe('the 35 second silence rule', () => {
  it('a ping every 15 s keeps one socket alive for minutes; pings do not count as new data', async () => {
    const { result } = await live()
    await tick(5)                                                     // let the refresh that follows "hello" finish
    const updated = result.current.lastUpdated
    for (let i = 0; i < 8; i++) { await tick(15000); act(() => last().emit({ type: 'ping' })) }   // 2 minutes
    expect(sockets()).toHaveLength(1)
    expect(result.current.status).toBe('live')
    expect(result.current.lastUpdated).toBe(updated)                  // "Updated X ago" is about DATA, pings leave it alone
    expect(result.current.lastMessageAt.getTime()).toBeGreaterThan(updated.getTime())
  })

  it('a message of ANY type (even an unknown one, even not JSON) resets the timer', async () => {
    await live()
    await tick(30000); act(() => last().emit({ type: 'something-new' }))
    await tick(30000); act(() => last().emit('not json at all'))
    await tick(30000)
    expect(sockets()).toHaveLength(1)
  })

  it('35 s of silence: socket closed, "reconnecting" at once, polling, then the existing backoff', async () => {
    const { result } = await live()
    const polled = latestCalls()
    await tick(34900)
    expect(result.current.status).toBe('live'); expect(sockets()).toHaveLength(1)   // not yet
    await tick(200)                                                   // 35.1 s of silence
    expect(sockets()[0].closed).toBe(true)
    expect(result.current.status).toBe('reconnecting')                // never "live" with frozen data
    expect(latestCalls()).toBe(polled + 1)                            // polling starts straight away
    await tick(5000)
    expect(latestCalls()).toBeGreaterThanOrEqual(polled + 2)          // ...and keeps going every 5 s
    expect(sockets()).toHaveLength(2)                                 // a new socket after the 1 s backoff
    hello()
    expect(result.current.status).toBe('live')
    const afterLive = latestCalls()
    await tick(20000)
    expect(latestCalls()).toBe(afterLive)                             // live again: polling stopped
  })

  it('a socket that never says hello is also dropped after 35 s, with a doubling backoff', async () => {
    await live()
    await tick(35100)                       // first idle drop (attempt 1: 1 s)
    await tick(1000); expect(sockets()).toHaveLength(2)
    await tick(35100)                       // the new socket stays silent: dropped again (attempt 2: 2 s)
    await tick(1500); expect(sockets()).toHaveLength(2)               // 2 s not over yet
    await tick(600);  expect(sockets()).toHaveLength(3)
  })
})

describe('reconnect right away', () => {
  it('on "online": the old socket is replaced immediately, and the backoff starts over', async () => {
    const { result } = await live()
    online()
    expect(sockets()[0].closed).toBe(true); expect(sockets()).toHaveLength(2)      // no waiting
    expect(result.current.status).toBe('reconnecting')                             // not "live" while replacing it
    hello(); expect(result.current.status).toBe('live')

    for (let i = 0; i < 3; i++) { act(() => last().drop()); await tick(2 ** i * 1000 + 50) }   // failures push the backoff up to 4 s
    const n = sockets().length
    act(() => last().drop())
    online()
    expect(sockets()).toHaveLength(n + 1)                             // immediate, not after 8 s
  })

  it('"online" before the first load finishes does not create a second socket', async () => {
    renderHook(() => useLiveSensors())
    online()
    await tick(5)
    expect(sockets()).toHaveLength(1)
  })

  it('tab visible again: a healthy socket is left alone, a silent one is replaced at once', async () => {
    await live()
    visibility('hidden'); visibility('visible')
    expect(sockets()).toHaveLength(1)                                 // fresh: nothing to do
    vi.setSystemTime(Date.now() + 40000)                              // the laptop slept: 40 s pass, no timer has run yet
    visibility('hidden'); expect(sockets()).toHaveLength(1)           // hidden: ignored
    visibility('visible')
    expect(sockets()).toHaveLength(2)                                 // replaced immediately
  })

  it('tab visible while waiting for a long backoff: reconnects now instead of waiting', async () => {
    await live()
    for (let i = 0; i < 4; i++) { act(() => last().drop()); await tick(2 ** i * 1000 + 50) }   // attempt 4: next wait 8 s
    const n = sockets().length
    act(() => last().drop())
    visibility('visible')
    expect(sockets()).toHaveLength(n + 1)
  })
})

describe('the badge', () => {
  it('never says Live when nothing has arrived for more than 35 s, even if no timer has fired', async () => {
    const fresh = new Date()
    const { rerender } = render(<StatusBar status="live" lastUpdated={fresh} lastMessageAt={fresh} />)
    expect(screen.getByText('Live')).toBeTruthy()
    vi.setSystemTime(Date.now() + 36000)                              // time jumped, the hook has not noticed
    await tick(1000)                                                  // the bar's own 1 s clock ticks
    expect(screen.queryByText('Live')).toBeNull()
    expect(screen.getByText('Reconnecting')).toBeTruthy()
    rerender(<StatusBar status="live" lastUpdated={fresh} lastMessageAt={new Date()} />)
    expect(screen.getByText('Live')).toBeTruthy()                     // a new message brings it back
  })
})

describe('cleanup', () => {
  it('unmount removes the listeners, clears every timer and closes the socket', async () => {
    const addW = vi.spyOn(window, 'addEventListener'), remW = vi.spyOn(window, 'removeEventListener')
    const addD = vi.spyOn(document, 'addEventListener'), remD = vi.spyOn(document, 'removeEventListener')
    const { unmount } = await live()
    expect(addW).toHaveBeenCalledWith('online', expect.any(Function))
    expect(addD).toHaveBeenCalledWith('visibilitychange', expect.any(Function))
    unmount()
    expect(remW).toHaveBeenCalledWith('online', addW.mock.calls.find((c) => c[0] === 'online')[1])
    expect(remD).toHaveBeenCalledWith('visibilitychange', addD.mock.calls.find((c) => c[0] === 'visibilitychange')[1])
    expect(vi.getTimerCount()).toBe(0)
    expect(sockets()[0].closed).toBe(true)
    const calls = fetchCalls.length
    online(); visibility('visible')
    await tick(120000)
    expect(sockets()).toHaveLength(1); expect(fetchCalls.length).toBe(calls)       // nothing comes back to life
  })

  it('unmount while reconnecting leaves nothing running', async () => {
    const { unmount } = await live()
    act(() => last().drop())
    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('StrictMode: one socket at start, and still only one live socket after an "online" event', async () => {
    renderHook(() => useLiveSensors(), { wrapper: StrictMode })
    await tick(5)
    expect(sockets()).toHaveLength(1)
    hello()
    online()
    expect(sockets()).toHaveLength(2)
    expect(sockets().filter((s) => !s.closed)).toHaveLength(1)
  })
})