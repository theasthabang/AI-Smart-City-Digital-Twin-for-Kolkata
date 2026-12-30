import { isStale } from '../utils/sensors.js'
import { Card, Icon } from './ui'

const STREAM = { connecting: 'Connecting…', live: 'Connected', reconnecting: 'Reconnecting…', offline: 'Not connected' }

// What is working right now, from what the page already knows. Nothing here is assumed to be fine.
export function SystemStatus({ status, sensors, now }) {
  const group = (real) => {
    const all = (sensors ?? []).filter((s) => (s.type === 'air_quality_real') === real)
    const ok = all.filter((s) => !isStale(s, now)).length
    return { text: all.length ? `${ok} of ${all.length} reporting` : 'No data', good: all.length > 0 && ok === all.length }
  }
  const rows = [
    { label: 'Live stream', text: STREAM[status] ?? STREAM.connecting, good: status === 'live' },
    { label: 'Simulated sensors', ...group(false) },
    { label: 'Real stations', ...group(true) },
  ]
  return (
    <Card as="section">
      <h2 className="insights__title">System status</h2>
      <ul className="status-list">
        {rows.map((row) => (
          <li key={row.label}>
            <span className={`dot status-list__dot${row.good ? ' status-list__dot--ok' : ''}`} aria-hidden="true" />
            <span>{row.label}</span><strong>{row.text}</strong>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function WhatIfCard({ onOpen }) {
  return (
    <Card as="section" className="what-if">
      <h2 className="insights__title"><Icon name="signal" size={18} /> What-if simulation</h2>
      <p>Change a traffic signal's green time and see the estimated effect on waiting before doing it on the road.</p>
      <button type="button" className="what-if__button" onClick={onOpen}>Open simulation</button>
    </Card>
  )
}

// From ml/results.txt (written by ml/train.py): mean absolute error of PM2.5 in µg/m³, test data from 1 October 2026.
// "Simple" is the best of three no-model guesses at that horizon. Update these numbers after training again.
const ACCURACY = [
  { ahead: '1 hour', model: 5.9, simple: 4.1 },
  { ahead: '6 hours', model: 11.1, simple: 13.6 },
  { ahead: '12 hours', model: 12.9, simple: 14.6 },
  { ahead: '24 hours', model: 14.3, simple: 14.7 },
  { ahead: 'All hours', model: 12.1, simple: 14.6 },
]

export function ForecastAccuracy() {
  return (
    <Card as="section">
      <h2 className="insights__title">Forecast accuracy</h2>
      <table className="accuracy">
        <thead>
          <tr><th scope="col">Ahead</th><th scope="col">LightGBM</th><th scope="col">Simple guess</th></tr>
        </thead>
        <tbody>
          {ACCURACY.map((row) => (
            <tr key={row.ahead}>
              <th scope="row">{row.ahead}</th>
              <td className={row.model < row.simple ? 'accuracy__best' : undefined}>{row.model.toFixed(1)}</td>
              <td className={row.simple < row.model ? 'accuracy__best' : undefined}>{row.simple.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">Average PM2.5 error in µg/m³, lower is better. Real stations only, tested on data from 1 October 2026.</p>
    </Card>
  )
}
