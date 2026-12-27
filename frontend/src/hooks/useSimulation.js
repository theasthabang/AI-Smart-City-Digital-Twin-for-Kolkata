import { useEffect, useState } from 'react'
import { simulate } from '../api/client.js'

const DEBOUNCE_MS = 250

// POST /simulate for the given inputs, 250 ms after the inputs stop changing (so dragging a slider sends one request,
// not fifty). An answer that arrives late for inputs that are no longer current is ignored.
// Returns { result, loading, error }. result keeps the last good answer while a new one is on its way.
export function useSimulation(inputs, delayMs = DEBOUNCE_MS) {
  const [state, setState] = useState({ result: null, loading: true, error: null })
  const key = JSON.stringify(inputs) // a new object with the same content is not a change

  useEffect(() => {
    let current = true // becomes false when newer inputs arrive or the screen closes: then this answer is outdated
    const controller = new AbortController()
    setState((prev) => ({ ...prev, loading: true }))
    const timer = setTimeout(async () => {
      try {
        const result = await simulate(JSON.parse(key), controller.signal)
        if (current) setState({ result, loading: false, error: null })
      } catch (err) {
        // On an error there is no trustworthy result for these inputs, so none is shown.
        if (current && err.name !== 'AbortError') setState({ result: null, loading: false, error: err.message })
      }
    }, delayMs)
    return () => {
      current = false
      clearTimeout(timer)
      controller.abort()
    }
  }, [key, delayMs])

  return state
}