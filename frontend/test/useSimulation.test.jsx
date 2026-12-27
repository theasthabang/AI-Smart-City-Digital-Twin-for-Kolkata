// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, renderHook } from '@testing-library/react'

const api = vi.hoisted(() => ({ simulate: vi.fn() }))
vi.mock('../src/api/client.js', () => api)

import { useSimulation } from '../src/hooks/useSimulation.js'

const IN = (main) => ({ main_green_s: main, current_main_green_s: 30, cycle_s: 90, lost_s: 10, main_rate: 0.12, cross_rate: 0.1, saturation_flow: 0.5 })
const tick = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
const deferred = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b }); return { promise, resolve, reject } }

beforeEach(() => { vi.useFakeTimers(); api.simulate.mockReset() })
afterEach(() => { cleanup(); vi.useRealTimers() })

describe('useSimulation', () => {
  it('waits 250 ms before it asks, then asks once', async () => {
    api.simulate.mockResolvedValue({ answer: 1 })
    const { result } = renderHook(() => useSimulation(IN(30)))
    expect(result.current).toEqual({ result: null, loading: true, error: null })
    await tick(249)
    expect(api.simulate).not.toHaveBeenCalled()
    await tick(2)
    expect(api.simulate).toHaveBeenCalledTimes(1)
    expect(api.simulate.mock.calls[0][0]).toEqual(IN(30))
    expect(result.current).toEqual({ result: { answer: 1 }, loading: false, error: null })
  })

  it('sends one request for a burst of changes, with the last inputs', async () => {
    api.simulate.mockResolvedValue({ answer: 1 })
    const { rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    for (const main of [31, 32, 33, 34, 35]) {              // a slider being dragged
      await tick(50)
      rerender({ main })
    }
    await tick(300)
    expect(api.simulate).toHaveBeenCalledTimes(1)
    expect(api.simulate.mock.calls[0][0].main_green_s).toBe(35)
  })

  it('a new object with the same content is not a change', async () => {
    api.simulate.mockResolvedValue({ answer: 1 })
    const { rerender } = renderHook(({ n }) => useSimulation(IN(30), 250 + n * 0), { initialProps: { n: 0 } })
    await tick(300)
    rerender({ n: 0 })
    rerender({ n: 0 })
    await tick(600)
    expect(api.simulate).toHaveBeenCalledTimes(1)
  })

  it('ignores an outdated answer that arrives after a newer one was asked for', async () => {
    const first = deferred(), second = deferred()
    api.simulate.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)                                           // request 1 is on its way
    rerender({ main: 45 })
    await tick(260)                                           // request 2 is on its way
    expect(api.simulate).toHaveBeenCalledTimes(2)
    await act(async () => { second.resolve({ for: 45 }) })    // the newer answer arrives first ...
    expect(result.current.result).toEqual({ for: 45 })
    await act(async () => { first.resolve({ for: 30 }) })     // ... then the old one, which must not win
    expect(result.current.result).toEqual({ for: 45 })
    expect(result.current.loading).toBe(false)
  })

  it('ignores an outdated answer that arrives while the newer one is still on its way', async () => {
    const first = deferred(), second = deferred()
    api.simulate.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    rerender({ main: 45 })
    await tick(260)
    await act(async () => { first.resolve({ for: 30 }) })
    expect(result.current.result).toBeNull()                  // not shown: it is for inputs that are no longer current
    expect(result.current.loading).toBe(true)
    await act(async () => { second.resolve({ for: 45 }) })
    expect(result.current.result).toEqual({ for: 45 })
  })

  it('keeps the last good answer on screen while a new one is on its way', async () => {
    api.simulate.mockResolvedValueOnce({ for: 30 })
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    api.simulate.mockReturnValueOnce(new Promise(() => {}))
    rerender({ main: 45 })
    expect(result.current).toEqual({ result: { for: 30 }, loading: true, error: null })
  })

  it('reports an error, and then shows no result for those inputs', async () => {
    api.simulate.mockResolvedValueOnce({ for: 30 }).mockRejectedValueOnce(new Error('The API refused the inputs: main_green_s too big'))
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    rerender({ main: 75 })
    await tick(260)
    expect(result.current).toEqual({ result: null, loading: false, error: 'The API refused the inputs: main_green_s too big' })
  })

  it('an answer that comes back after an error for newer inputs is also ignored', async () => {
    const first = deferred()
    api.simulate.mockReturnValueOnce(first.promise).mockRejectedValueOnce(new Error('down'))
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    rerender({ main: 45 })
    await tick(260)
    await act(async () => { first.resolve({ for: 30 }) })
    expect(result.current).toEqual({ result: null, loading: false, error: 'down' })
  })

  it('an outdated request that fails late does not replace the newer answer with an error', async () => {
    const first = deferred(), second = deferred()
    api.simulate.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    rerender({ main: 45 })
    await tick(260)
    await act(async () => { second.resolve({ for: 45 }) })
    await act(async () => { first.reject(new Error('too late and wrong')) })
    expect(result.current).toEqual({ result: { for: 45 }, loading: false, error: null })
  })

  it('a request that was cancelled on purpose is not an error', async () => {
    api.simulate.mockImplementation((_body, signal) => new Promise((_resolve, reject) => {
      signal.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' })))
    }))
    const { result, rerender } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    rerender({ main: 45 })                                                    // cancels the first request
    await tick(10)
    expect(result.current.error).toBeNull()
  })

  it('cancels the request of old inputs, and the request of a closed screen', async () => {
    const signals = []
    api.simulate.mockImplementation((_body, signal) => { signals.push(signal); return new Promise(() => {}) })
    const { rerender, unmount } = renderHook(({ main }) => useSimulation(IN(main)), { initialProps: { main: 30 } })
    await tick(260)
    rerender({ main: 45 })
    expect(signals[0].aborted).toBe(true)                     // the old request is cancelled at once
    await tick(260)
    expect(signals[1].aborted).toBe(false)
    unmount()
    expect(signals[1].aborted).toBe(true)
  })

  it('an unmounted screen never asks at all', async () => {
    const { unmount } = renderHook(() => useSimulation(IN(30)))
    unmount()
    await tick(1000)
    expect(api.simulate).not.toHaveBeenCalled()
  })
})