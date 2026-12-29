import { formatAqi, getAqiCategory } from '../utils/aqi.js'
import { summarize } from '../utils/sensors.js'
import { Card, Icon, Stat } from './ui'

// alertCount: number of ACTIVE alerts (not yet acknowledged), or null while it is unknown (loading, or the alerts API failed)
export default function SummaryCards({ sensors, now, loading = false, alertCount = null }) {
  const s = sensors ? summarize(sensors, now) : null
  const hasLive = s !== null && s.live > 0
  const avgCategory = hasLive ? getAqiCategory(s.avg) : null
  const waiting = loading && !sensors // first load: show skeletons instead of dashes

  return (
    <section className="tiles" aria-label="City summary" aria-busy={waiting}>
      <Card>
        <Stat
          label={<><Icon name="gauge" />City average AQI</>}
          loading={waiting}
          value={hasLive ? formatAqi(s.avg) : '—'}
          hint={
            hasLive ? (
              <>
                <span className="dot" style={{ background: avgCategory.color }} aria-hidden="true" />
                {avgCategory.label} · simulated sensors
              </>
            ) : (
              'No live data'
            )
          }
        />
      </Card>
      <Card>
        <Stat
          label={<><Icon name="pin" />Worst sensor</>}
          size="md"
          loading={waiting}
          value={hasLive ? s.worst.name : '—'}
          hint={hasLive ? `AQI ${formatAqi(s.worst.aqi)} · simulated` : 'No live data'}
        />
      </Card>
      <Card>
        <Stat
          label={<><Icon name="wave" />Sensors above 200</>}
          loading={waiting}
          value={hasLive ? s.above200 : '—'}
          hint={hasLive ? `of ${s.live} simulated sensors` : 'No live data'}
        />
      </Card>
      <Card>
        <Stat
          label={<><Icon name="bell" />Active alerts</>}
          value={alertCount ?? '—'}
          hint={alertCount === null ? 'Not available' : alertCount === 0 ? 'Nothing waiting' : 'not yet acknowledged'}
        />
      </Card>
    </section>
  )
}