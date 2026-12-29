import { timeAgo } from '../utils/time.js'
import { Badge, Icon } from './ui'

export default function AlertList({ alerts, error, now, selectedSensorId, onSelectSensor, onAcknowledge, pendingIds = [], ackError, canAcknowledge = true }) {
  return (
    <section className="alert-list" aria-label="Alerts">
      <h2 className="alert-list__title">
        <Icon name="bell" />
        Alerts <span className="alert-list__count">({alerts?.length ?? 0})</span>
      </h2>
      {error && <p className="note note--error">Couldn't load alerts. {error}</p>}
      {ackError && <p className="note note--error" role="alert">{ackError}</p>}
      {alerts?.length === 0 && <p className="note">No open alerts.</p>}
      {!canAcknowledge && alerts?.length > 0 && <p className="note">Sign in as operator or admin to acknowledge alerts.</p>}
      <ul className="alert-list__items">
        {(alerts ?? []).map((a) => (
          <li key={a.id} className={`alert-item${a.sensor_id != null && a.sensor_id === selectedSensorId ? ' alert-item--selected' : ''}`}>
            <div className="alert-item__head">
              <Badge tone={a.severity === 'critical' ? 'error' : 'warning'}>{a.severity}</Badge>
              <span className="alert-item__status">{a.status}</span>
            </div>
            <button type="button" className="alert-item__body" disabled={a.sensor_id == null} onClick={() => onSelectSensor(a.sensor_id)}>
              <span className="alert-item__sensor">{a.sensor_name ?? 'All sensors'}</span>
              <span>{a.message}</span>
            </button>
            <div className="alert-item__foot">
              <span className="alert-item__time">{timeAgo(now - Date.parse(a.created_at))}</span>
              {a.status === 'active' && canAcknowledge && (
                <button type="button" className="alert-ack" disabled={pendingIds.includes(a.id)} onClick={() => onAcknowledge(a.id)}>
                  Acknowledge
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}