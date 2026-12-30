// Plain SVG charts of the city average: a small sparkline for a summary card and the 24-hour card.
const path = (points, width, height, top) => {
  const first = Date.parse(points[0].timestamp)
  const span = Date.parse(points[points.length - 1].timestamp) - first || 1
  return points.map((p, i) => {
    const x = ((Date.parse(p.timestamp) - first) / span) * width
    const y = height - (Math.min(p.aqi, top) / top) * height
    return `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`
  }).join('')
}

const ceiling = (points) => Math.max(100, Math.ceil(Math.max(...points.map((p) => p.aqi)) / 50) * 50)
const clock = (timestamp) => new Date(timestamp).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' })

export function Sparkline({ points }) {
  if (!points || points.length < 2) return null
  return (
    <svg className="spark" viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true">
      <path d={path(points, 100, 26, ceiling(points))} />
    </svg>
  )
}

export default function CityTrend({ points }) {
  const enough = points !== null && points.length >= 2
  const top = enough ? ceiling(points) : 100
  const values = enough ? points.map((p) => p.aqi) : []
  const low = Math.round(Math.min(...values))
  const high = Math.round(Math.max(...values))
  return (
    <section className="panel trend" aria-label="City trend">
      <h2 className="panel__heading">City AQI, last 24 hours</h2>
      {points === null ? <p className="note">Loading…</p> : !enough ? <p className="note">Not enough data yet.</p> : (
        <>
          <div className="trend__plot">
            <div className="trend__scale" aria-hidden="true"><span>{top}</span><span>{top / 2}</span><span>0</span></div>
            <svg viewBox="0 0 300 100" preserveAspectRatio="none" role="img" aria-label={`City average between ${low} and ${high}`}>
              <path className="trend__area" d={`${path(points, 300, 100, top)}L300 100L0 100Z`} />
              <path className="trend__line" d={path(points, 300, 100, top)} />
            </svg>
          </div>
          <div className="trend__times" aria-hidden="true"><span>{clock(points[0].timestamp)}</span><span>{clock(points[points.length - 1].timestamp)}</span></div>
          <p className="note">Lowest {low}, highest {high}. Simulated sensors.</p>
        </>
      )}
    </section>
  )
}
