import { useChartPoints } from '../hooks/useChartPoints.js'
import { useForecast } from '../hooks/useForecast.js'
import { useSensorHistory } from '../hooks/useSensorHistory.js'
import { formatAqi } from '../utils/aqi.js'
import { getSensorStatus } from '../utils/sensors.js'
import { timeAgo } from '../utils/time.js'
import AqiChart from './AqiChart.jsx'
import { Chip, Skeleton, Stat } from './ui'

const fmt = (value, digits = 1) => (value == null ? '—' : Number(value).toFixed(digits))

export default function SensorPanel({ sensor, now, onClose }) {
  const history = useSensorHistory(sensor ? sensor.id : null, 24)

  // History from the API plus every new reading while this sensor is selected (24-hour window).
  // Recharts wants { t, aqi } rows; t = milliseconds since epoch (UTC).
  const points = useChartPoints(history.data, sensor)
  const forecast = useForecast(sensor ? sensor.id : null) // the next 24 hours, refreshed every 30 s

  if (!sensor) {
    return (
      <aside className="panel panel--empty">
        <p>Select a sensor on the map or in the list to see its details and the last 24 hours.</p>
      </aside>
    )
  }

  const status = getSensorStatus(sensor, now)

  return (
    <aside className="panel" aria-label={`Details for ${sensor.name}`}>
      <div className="panel__head">
        <h2 className="panel__title">{sensor.name}</h2>
        <button className="icon-btn" onClick={onClose} aria-label="Close panel">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
            <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />
          </svg>
        </button>
      </div>

      <div className="metrics">
        <div className="metric">
          <Stat
            label="AQI"
            size="xl"
            value={sensor.aqi == null ? '—' : formatAqi(sensor.aqi)}
            hint={<Chip status={status} />}
          />
        </div>
        <div className="metric">
          <Stat label="PM2.5" size="xl" value={fmt(sensor.pm25)} hint="µg/m³" />
        </div>
        <div className="metric">
          <Stat label="Temperature" size="xl" value={fmt(sensor.temperature)} hint={sensor.type === 'air_quality_real' ? '°C, estimate' : '°C'} />
        </div>
      </div>

      <p className="advice">
        <strong>What this means:</strong> {status.advice}
      </p>

      <p className="note">
        {sensor.timestamp ? `Last reading ${timeAgo(now - Date.parse(sensor.timestamp))}.` : 'No readings yet.'}
        {status.stale && sensor.timestamp && ' It is too old, so this sensor is shown in grey.'}
        {sensor.type === 'air_quality_real' && (
          <>
            {' '}Temperature is a weather-model estimate from{' '}
            <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>.
          </>
        )}
      </p>

      <h3 className="panel__section">AQI, last 24 hours and forecast (IST)</h3>
      {history.loading && (
        <div aria-busy="true">
          <Skeleton block height={220} />
          <span className="sr-only">Loading history…</span>
        </div>
      )}
      {history.error && (
        <p className="note note--error" role="alert">
          Couldn't load history. {history.error}
        </p>
      )}
      {history.data && points.length === 0 && <p className="note">No readings in the last 24 hours.</p>}
      {!history.loading && points.length > 0 && (
        <AqiChart points={points} forecast={forecast} now={now} sensorName={sensor.name} />
      )}
    </aside>
  )
}