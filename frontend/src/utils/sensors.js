import { STALE_CATEGORY, formatAqi, getAqiCategory } from './aqi.js'

export const STALE_AFTER_MS = 2 * 60 * 1000 // older than 2 minutes = stale

// A sensor is stale if it has never reported, or its newest reading is too old.
// `now` must come from useNow() / serverNow() (the server's clock), never straight from Date.now().
export function isStale(sensor, now) {
  if (sensor.aqi == null || !sensor.timestamp) return true
  // real stations report hourly and some hours late
  const limit = sensor.type === 'air_quality_real' ? 8 * 60 * 60 * 1000 : STALE_AFTER_MS
  return now - Date.parse(sensor.timestamp) > limit
}

// One place that decides everything a sensor looks like: { stale, id, label, color, tint, textColor, advice, display }.
// `display` is the text for markers and lists: the rounded AQI ("500+" above 500), or "--" for a stale sensor.
export function getSensorStatus(sensor, now) {
  if (isStale(sensor, now)) return { stale: true, ...STALE_CATEGORY, display: '--' }
  return { stale: false, ...getAqiCategory(sensor.aqi), display: formatAqi(sensor.aqi) }
}

// Numbers for the summary cards. Stale sensors are left out: they don't describe the city right now.
export function summarize(sensors, now) {
  const live = sensors.filter((s) => !isStale(s, now) && s.type !== 'air_quality_real')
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