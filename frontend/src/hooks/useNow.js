import { useEffect, useState } from 'react'

// Returns the current time (ms) and re-renders every `intervalMs`,
// so "x seconds ago" text and stale checks keep moving without new data.
export function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(id)
  }, [intervalMs])
  return now
}