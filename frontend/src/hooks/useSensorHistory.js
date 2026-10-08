import { useEffect, useState } from 'react'
import { getHistory } from '../api/client.js'

// Loads the last `hours` of readings for one sensor whenever `id` changes (id = null: do nothing).
export function useSensorHistory(id, hours = 24) {
  const [state, setState] = useState({ data: null, loading: false, error: null })

  useEffect(() => {
    if (id == null) {
      setState({ data: null, loading: false, error: null })
      return
    }
    // If the user clicks another sensor before this finishes, abort so an old answer can't overwrite the new one.
    const controller = new AbortController()
    setState({ data: null, loading: true, error: null })
    getHistory(id, hours, controller.signal)
      .then((rows) => {
        if (!Array.isArray(rows)) throw new Error('Unexpected response from the API.')
        setState({ data: rows, loading: false, error: null })
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setState({ data: null, loading: false, error: err.message })
      })
    return () => controller.abort()
  }, [id, hours])

  return state
}