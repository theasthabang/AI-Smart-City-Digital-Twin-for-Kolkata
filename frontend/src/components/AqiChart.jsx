import { Area, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { mergeHistoryAndForecast } from '../utils/chartData.js'
import { formatIstTime, istTicks } from '../utils/time.js'


function Tip({ active, payload }) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return (
    <div className="chart-tip">
      <p className="chart-tip__time">{formatIstTime(row.t)} IST</p>
      {row.aqi != null && <p>AQI {Math.round(row.aqi)}</p>}
      {row.pred != null && !row.anchor && (
        <p>Forecast {Math.round(row.pred)} ({Math.round(row.band[0])} to {Math.round(row.band[1])})</p>
      )}
    </div>
  )
}

export default function AqiChart({ points, forecast, now, sensorName }) {
const rows = Array.isArray(forecast) ? forecast : forecast?.data
const { data, hasForecast } = mergeHistoryAndForecast(points, rows, now)
  const min = data[0].t
  const max = data[data.length - 1].t

  return (
    <figure style={{ margin: 0 }} aria-label={`AQI chart for ${sensorName}`}>
      <ResponsiveContainer width="100%" height={220}>
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          <XAxis dataKey="t" type="number" domain={[min, max]} ticks={istTicks(min, max, 8)} tickFormatter={formatIstTime} />
          <YAxis domain={[0, 'auto']} />
          <Tooltip content={<Tip />} />
          <Area dataKey="band" stroke="none" fill="var(--accent)" fillOpacity={0.15} isAnimationActive={false} />
          <Line dataKey="aqi" stroke="var(--accent)" strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey="pred" stroke="var(--accent)" strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
      <figcaption className="chart-caption">
        Solid line: readings. {hasForecast ? 'Dashed line: forecast (an estimate).' : 'No forecast yet.'}
      </figcaption>
    </figure>
  )
}