import { getAqiCategory } from '../utils/aqi.js'
import { summarize } from '../utils/sensors.js'
import { Card, Stat } from './ui'

export default function SummaryCards({ sensors, now, loading = false }) {
  const s = sensors ? summarize(sensors, now) : null
  const hasLive = s !== null && s.live > 0
  const avgCategory = hasLive ? getAqiCategory(s.avg) : null
  const waiting = loading && !sensors // first load: show skeletons instead of dashes

  return (
    <section className="tiles" aria-label="City summary" aria-busy={waiting}>
      <Card>
        <Stat
          label="City average AQI"
          loading={waiting}
          value={hasLive ? s.avg : '—'}
          hint={
            hasLive ? (
              <>
                <span className="dot" style={{ background: avgCategory.color }} aria-hidden="true" />
                {avgCategory.label}
              </>
            ) : (
              'No live data'
            )
          }
        />
      </Card>
      <Card>
        <Stat
          label="Worst sensor"
          size="md"
          loading={waiting}
          value={hasLive ? s.worst.name : '—'}
          hint={hasLive ? `AQI ${Math.round(s.worst.aqi)}` : 'No live data'}
        />
      </Card>
      <Card>
        <Stat
          label="Sensors above 200"
          loading={waiting}
          value={hasLive ? s.above200 : '—'}
          hint={hasLive ? `of ${s.live} live sensors` : 'No live data'}
        />
      </Card>
    </section>
  )
}