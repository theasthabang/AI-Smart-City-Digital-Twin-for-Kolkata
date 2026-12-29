import { getSensorStatus } from '../utils/sensors.js'
import { Icon } from './ui'

export default function SensorList({ sensors, now, selectedId, onSelect }) {
  return (
    <section className="sensor-list" id="sensor-list" tabIndex={-1} aria-label="Sensors">
      <h2 className="sensor-list__title">
        <Icon name="pin" />
        Sensors <span className="sensor-list__count">({sensors?.length ?? 0})</span>
      </h2>
      <ul className="sensor-list__items">
        {(sensors ?? []).map((sensor) => {
          const status = getSensorStatus(sensor, now)
          const selected = sensor.id === selectedId
          return (
            <li key={sensor.id}>
              <button
                type="button"
                data-sensor-id={sensor.id}
                className={`sensor-row${selected ? ' sensor-row--selected' : ''}`}
                aria-pressed={selected}
                onClick={() => onSelect(sensor.id)}
              >
                <span className="sensor-row__swatch" style={{ background: status.color }} aria-hidden="true" />
                <span className="sensor-row__main">
                  <span className="sensor-row__name">{sensor.name}</span>
                  <span>{status.label}</span>
                </span>
                <span className="sensor-row__aqi">{status.display}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}