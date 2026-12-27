// Rows for the sensor chart: the actual readings plus the forecast. Pure, so it is easy to test.
//   points:   [{ t, aqi }, ...]   actual readings, t = milliseconds since epoch (UTC), oldest first
//   forecast: [{ target_time, aqi_pred, aqi_low, aqi_high }, ...] from GET /sensors/{id}/forecast (or null)
//   nowMs:    the current time on the SERVER's clock (serverNow())
// Returns { data, hasForecast }. data rows are { t, aqi } for the past and { t, pred, band: [low, high] } for the future.
export function mergeHistoryAndForecast(points, forecast, nowMs) {
  const actual = points.map((p) => ({ t: p.t, aqi: p.aqi }))
  const lastActualT = actual.length ? actual[actual.length - 1].t : -Infinity

  const future = (forecast ?? [])
    .map((r) => ({
      t: Date.parse(r.target_time),
      pred: r.aqi_pred,
      band: [r.aqi_low ?? r.aqi_pred, r.aqi_high ?? r.aqi_pred], // no band stored: a band of width 0
    }))
    .filter((r) => Number.isFinite(r.t) && r.t > nowMs && r.t > lastActualT) // only hours that are still ahead
    .sort((a, b) => a.t - b.t)

  if (future.length > 0 && actual.length > 0) {
    // The dashed line starts where the solid line ends. This first point is NOT a forecast value (anchor).
    const last = actual[actual.length - 1]
    actual[actual.length - 1] = { ...last, pred: last.aqi, anchor: true }
  }
  return { data: [...actual, ...future], hasForecast: future.length > 0 }
}