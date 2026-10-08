const HOUR_MS = 60 * 60 * 1000
const IST_OFFSET_MS = 5.5 * HOUR_MS // India has no daylight saving: always UTC+05:30

// "just now", "12 seconds ago", "3 minutes ago", ...
export function timeAgo(ms) {
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 2) return 'just now'
  if (s < 60) return `${s} seconds ago`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} minute${m === 1 ? '' : 's'} ago`
  const h = Math.floor(m / 60)
  return `${h} hour${h === 1 ? '' : 's'} ago`
}

// Everything is stored and sent as UTC. We convert to IST only here, for display.
export function formatIstTime(ms) {
  return new Date(ms).toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  })
}

// Chart x-axis ticks on whole IST hours (every `stepHours`), so labels read 04:00, 08:00, ...
export function istTicks(minMs, maxMs, stepHours = 4) {
  const step = stepHours * HOUR_MS
  const ticks = []
  for (let t = Math.ceil((minMs + IST_OFFSET_MS) / step) * step - IST_OFFSET_MS; t <= maxMs; t += step) {
    ticks.push(t)
  }
  return ticks
}