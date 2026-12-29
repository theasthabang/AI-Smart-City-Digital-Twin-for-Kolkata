import { AQI_BANDS, STALE_COLOR } from '../utils/aqi.js'

// Each row has a text label + range, so meaning never depends on color alone.
export default function Legend() {
  return (
    <aside className="legend" aria-label="AQI legend">
      <h2>Air quality index (CPCB)</h2>
      <ul>
        {AQI_BANDS.map((band) => (
          <li key={band.id}>
            <span className="dot" style={{ background: band.color }} aria-hidden="true" />
            <span>
              {band.label} <span className="range">({band.range})</span>
            </span>
          </li>
        ))}
        <li>
          <span className="dot" style={{ background: STALE_COLOR }} aria-hidden="true" />
          <span>
            No recent data <span className="range">(over 2 min old; real stations 8 h)</span>
          </span>
        </li>
      </ul>
      <p className="legend__note">Above 500 is shown as 500+ and counted as Severe.</p>
    </aside>
  )
}