import { AQI_BANDS, formatAqi, getAqiCategory } from '../utils/aqi.js'
import { isStale } from '../utils/sensors.js'
import { Card } from './ui'

const SEVERITIES = [
  { id: 'critical', label: 'Critical', color: 'var(--error)' },
  { id: 'warning', label: 'Warning', color: 'var(--warning)' },
]
const TYPES = [
  { id: 'forecast', label: 'From a forecast' },
  { id: 'anomaly', label: 'Unusual reading' },
]

// One labelled horizontal bar. The number is always written, so the bar is only an extra.
function Bar({ label, value, max, color }) {
  return (
    <>
      <span className="bar__label">{label}</span>
      <span className="bar__track" aria-hidden="true"><span style={{ width: `${max ? (value / max) * 100 : 0}%`, background: color }} /></span>
    </>
  )
}

// Three small charts under the map, all from the data already on the page. Like the summary cards,
// the AQI ones use the simulated sensors that are reporting now.
export default function Insights({ sensors, alerts, now, onSelect, children }) {
  const live = (sensors ?? []).filter((s) => !isStale(s, now) && s.type !== 'air_quality_real')
  const bands = AQI_BANDS.map((band) => ({ ...band, count: live.filter((s) => getAqiCategory(s.aqi).id === band.id).length }))
  const top = [...live].sort((a, b) => b.aqi - a.aqi).slice(0, 5)
  const open = alerts ?? []
  const count = (key, id) => open.filter((a) => a[key] === id).length

  return (
    <div className="insights">
      <Card as="section">
        <h2 className="insights__title">Air quality levels</h2>
        <p className="note">Simulated sensors in each CPCB band</p>
        {live.length === 0 ? <p className="note">No live data.</p> : (
          <ul className="bars">
            {bands.map((band) => (
              <li key={band.id}><Bar label={band.label} value={band.count} max={live.length} color={band.color} /><strong>{band.count}</strong></li>
            ))}
          </ul>
        )}
      </Card>
      <Card as="section">
        <h2 className="insights__title">Highest readings now</h2>
        <p className="note">Top 5 simulated sensors. Press one to see its details.</p>
        {top.length === 0 ? <p className="note">No live data.</p> : (
          <ol className="bars">
            {top.map((s) => (
              <li key={s.id}>
                <button type="button" className="bars__pick" onClick={() => onSelect(s.id)}>
                  <Bar label={s.name} value={Math.min(s.aqi, 500)} max={500} color={getAqiCategory(s.aqi).color} /><strong>{formatAqi(s.aqi)}</strong>
                </button>
              </li>
            ))}
          </ol>
        )}
      </Card>
      <Card as="section">
        <h2 className="insights__title">Open alerts</h2>
        <p className="note">By severity and by source</p>
        {alerts == null ? <p className="note">Not available.</p> : open.length === 0 ? <p className="note">No open alerts.</p> : (
          <>
            <ul className="bars">
              {SEVERITIES.map((s) => (
                <li key={s.id}><Bar label={s.label} value={count('severity', s.id)} max={open.length} color={s.color} /><strong>{count('severity', s.id)}</strong></li>
              ))}
            </ul>
            <ul className="bars bars--second">
              {TYPES.map((t) => (
                <li key={t.id}><Bar label={t.label} value={count('type', t.id)} max={open.length} color="var(--accent)" /><strong>{count('type', t.id)}</strong></li>
              ))}
            </ul>
          </>
        )}
      </Card>
      {children}
    </div>
  )
}
