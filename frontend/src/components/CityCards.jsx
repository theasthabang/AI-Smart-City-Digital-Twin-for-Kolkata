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
