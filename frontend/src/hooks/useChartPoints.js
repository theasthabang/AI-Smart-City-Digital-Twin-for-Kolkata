import { useEffect, useMemo, useState } from 'react'
import { appendLivePoint, mergeSeries } from '../utils/series.js'

// Chart data for the selected sensor: the 24 h history from the API plus every new reading that
// arrives while it is selected. `t` = milliseconds since epoch (UTC).
export function useChartPoints(rows, sensor) {
  const base = useMemo(
    () => (rows ?? []).map((r) => ({ t: Date.parse(r.timestamp), aqi: r.aqi })),
    [rows],
  )
  const [live, setLive] = useState([])

  const sensorId = sensor?.id
  const t = sensor?.timestamp ? Date.parse(sensor.timestamp) : null
  const aqi = sensor?.aqi

  // Selecting another sensor starts a fresh live series.
  useEffect(() => setLive([]), [sensorId])
  // Every new reading of the selected sensor (declared after the reset, so it also adds the current one).
  useEffect(() => {
    if (t == null || aqi == null) return
    setLive((prev) => appendLivePoint(prev, { t, aqi }))
  }, [sensorId, t, aqi])

  return useMemo(() => mergeSeries(base, live), [base, live])
}