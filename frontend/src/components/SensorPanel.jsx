import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useChartPoints } from '../hooks/useChartPoints.js'
import { useSensorHistory } from '../hooks/useSensorHistory.js'
import { getSensorStatus } from '../utils/sensors.js'
import { formatIstTime, istTicks, timeAgo } from '../utils/time.js'
import { Badge, Skeleton, Stat } from './ui'

const fmt = (value, digits = 1) => (value == null ? '—' : Number(value).toFixed(digits))

// Chart text and lines use the design tokens through CSS variables, so the chart follows the theme.
const AXIS_TICK = { fill: 'var(--muted)', fontSize: 12 }
const TOOLTIP_STYLE = {
  background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8,
  boxShadow: 'none', fontSize: 12, color: 'var(--text)',
}

export default function SensorPanel({ sensor, now, onClose }) {
  const history = useSensorHistory(sensor ? sensor.id : null, 24)

  // History from the API plus every new reading while this sensor is selected (24-hour window).
  // Recharts wants { t, aqi } rows; t = milliseconds since epoch (UTC).
  const points = useChartPoints(history.data, sensor)

  if (!sensor) {
    return (
      <aside className="panel panel--empty">
        <p>Click a sensor on the map to see its details and the last 24 hours.</p>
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
            value={sensor.aqi == null ? '—' : Math.round(sensor.aqi)}
            hint={<Badge dotColor={status.color}>{status.label}</Badge>}
          />
        </div>
        <div className="metric">
          <Stat label="PM2.5" size="xl" value={fmt(sensor.pm25)} hint="µg/m³" />
        </div>
        <div className="metric">
          <Stat label="Temperature" size="xl" value={fmt(sensor.temperature)} hint="°C" />
        </div>
      </div>

      <p className="note">
        {sensor.timestamp ? `Last reading ${timeAgo(now - Date.parse(sensor.timestamp))}.` : 'No readings yet.'}
        {status.stale && sensor.timestamp && ' It is over 2 minutes old, so this sensor is shown in grey.'}
      </p>

      <h3 className="panel__section">AQI, last 24 hours (IST)</h3>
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
        <div role="img" aria-label={`Line chart of AQI for ${sensor.name} over the last 24 hours`}>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
              <CartesianGrid stroke="var(--border)" vertical={false} />
              <XAxis
                dataKey="t"
                type="number"
                domain={['dataMin', 'dataMax']}
                ticks={istTicks(points[0].t, points[points.length - 1].t)}
                tickFormatter={formatIstTime}
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={false}
              />
              <YAxis domain={[0, 'auto']} tick={AXIS_TICK} tickLine={false} axisLine={false} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={{ color: 'var(--muted)' }}
                itemStyle={{ color: 'var(--text)' }}
                labelFormatter={(t) => `${formatIstTime(t)} IST`}
                formatter={(value) => [Math.round(value), 'AQI']}
              />
              {/* A thin accent line, no fill. The AQI band colors are reserved for markers and badges. */}
              <Line type="monotone" dataKey="aqi" stroke="var(--accent)" strokeWidth={1.5} dot={false} activeDot={{ r: 3 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </aside>
  )
}