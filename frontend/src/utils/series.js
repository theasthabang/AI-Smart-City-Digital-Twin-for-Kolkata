// Chart helpers: history rows come from the API (5-minute averages); live readings are appended to them.
const DAY_MS = 24 * 60 * 60 * 1000
const LIVE_BUCKET_MS = 30 * 1000 // at most one live point per 30 s; newer readings replace the last one

// Add a live point { t, aqi } and keep a 24-hour window. Without the 30 s rule a page left open
// would collect 17,000 points a day (the simulator sends every 5 s).
export function appendLivePoint(live, point) {
  const last = live[live.length - 1]
  if (last && point.t <= last.t) return live // old or repeated: ignore
  const sameBucket = last && Math.floor(point.t / LIVE_BUCKET_MS) === Math.floor(last.t / LIVE_BUCKET_MS)
  const next = sameBucket ? [...live.slice(0, -1), point] : [...live, point]
  const cutoff = point.t - DAY_MS
  return next.filter((p) => p.t >= cutoff)
}

// History first, then the live points that came after it, trimmed to the last 24 hours.
export function mergeSeries(base, live) {
  if (live.length === 0) return base
  const merged = [...base.filter((p) => p.t < live[0].t), ...live]
  const cutoff = merged[merged.length - 1].t - DAY_MS
  return merged.filter((p) => p.t >= cutoff)
}