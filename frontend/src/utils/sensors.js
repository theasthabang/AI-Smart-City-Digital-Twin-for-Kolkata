import { getAqiCategory, STALE_COLOR } from './aqi.js'

export const STALE_AFTER_MS = 2 * 60 * 1000 // older than 2 minutes = stale

// A sensor is stale if it has never reported, or its newest reading is too old.
export function isStale(sensor, now) {
  if (sensor.aqi == null || !sensor.timestamp) return true
  return now - Date.parse(sensor.timestamp) > STALE_AFTER_MS
}

// One place that decides label + color for a sensor (grey if stale, else its AQI band).
export function getSensorStatus(sensor, now) {
  if (isStale(sensor, now)) return { stale: true, label: 'No recent data', color: STALE_COLOR }
  return { stale: false, ...getAqiCategory(sensor.aqi) }
}

// Numbers for the summary cards. Stale sensors are left out: they don't describe the city right now.
export function summarize(sensors, now) {
  const live = sensors.filter((s) => !isStale(s, now))
  if (live.length === 0) {
    return { total: sensors.length, live: 0, avg: null, worst: null, above200: 0 }
  }
  return {
    total: sensors.length,
    live: live.length,
    avg: Math.round(live.reduce((sum, s) => sum + s.aqi, 0) / live.length),
    worst: live.reduce((a, b) => (b.aqi > a.aqi ? b : a)),
    above200: live.filter((s) => s.aqi > 200).length,
  }
}