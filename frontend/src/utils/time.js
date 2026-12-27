const HOUR_MS = 60 * 60 * 1000
const IST_OFFSET_MS = 5.5 * HOUR_MS

// Server clock: browser clock plus the offset learned from server_time
let offsetMs = 0
const listeners = new Set()

export const serverNow = () => Date.now() + offsetMs

export function syncClock(serverTime) {
  const t = Date.parse(serverTime)
  if (!Number.isFinite(t)) return
  offsetMs = t - Date.now()
  listeners.forEach((listener) => listener())
}

export function onClockChange(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function timeAgo(ms) {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 2) return 'just now'
  if (s < 60) return `${s} seconds ago`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} minute${m === 1 ? '' : 's'} ago`
  const h = Math.floor(m / 60)
  return `${h} hour${h === 1 ? '' : 's'} ago`
}

export function formatIstTime(ms) {
  return new Date(ms).toLocaleTimeString('en-GB', {
    hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata',
  })
}

export function istTicks(minMs, maxMs, stepHours = 4) {
  const step = stepHours * HOUR_MS
  const ticks = []
  for (let t = Math.ceil((minMs + IST_OFFSET_MS) / step) * step - IST_OFFSET_MS; t <= maxMs; t += step) {
    ticks.push(t)
  }
  return ticks
}