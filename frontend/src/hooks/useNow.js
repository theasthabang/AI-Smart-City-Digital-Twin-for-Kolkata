import { useEffect, useState } from 'react'
import { onClockChange, serverNow } from '../utils/time.js'

// Returns the current time in ms on the SERVER's clock (browser clock + the offset learned from server_time),
// and re-renders every `intervalMs`, so "x seconds ago" text and stale checks keep moving without new data.
// It also updates at once when the offset changes, so a wrong browser clock is fixed as soon as the first data arrives.
export function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => serverNow())
  useEffect(() => {
    const update = () => setNow(serverNow())
    const id = setInterval(update, intervalMs)
    const stopListening = onClockChange(update)
    update() // the offset may have changed between the first render and this effect
    return () => {
      clearInterval(id)
      stopListening()
    }
  }, [intervalMs])
  return now
}