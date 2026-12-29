import { useCallback, useEffect, useState } from 'react'
import { getAdminOverview, getAuditLog } from '../api/client.js'

const ACTIONS = { 'alert.acknowledge': 'Acknowledged', 'readings.upload': 'Uploaded readings' }

const when = (value) => (value ? new Date(value).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' }) : 'none')

// Admin only. The API checks the role again; this screen only shows what it answers.
export default function AdminPanel() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setBusy(true)
    try {
      const [overview, log] = await Promise.all([getAdminOverview(), getAuditLog()])
      setData({ overview, entries: log.entries })
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const o = data?.overview
  return (
    <section className="admin" aria-label="Admin">
      <div className="admin__head">
        <h2>Admin</h2>
        <button type="button" className="account__button" onClick={load} disabled={busy}>{busy ? 'Loading…' : 'Refresh'}</button>
      </div>
      {error && <p className="note note--error" role="alert">Couldn't load the admin data. {error}</p>}
      {o && (
        <dl className="admin__stats">
          <div><dt>Sensors reporting (last 8 h)</dt><dd>{o.sensors_reporting} of {o.sensors}</dd></div>
          <div><dt>Active alerts</dt><dd>{o.active_alerts}</dd></div>
          <div><dt>Acknowledged alerts</dt><dd>{o.acknowledged_alerts}</dd></div>
          <div><dt>Newest reading</dt><dd>{when(o.newest_reading)}</dd></div>
          <div><dt>Newest forecast</dt><dd>{when(o.newest_forecast)}</dd></div>
        </dl>
      )}
      <h3>Audit log</h3>
      {data?.entries.length === 0 && <p className="note">No changes have been made yet.</p>}
      {data?.entries.length > 0 && (
        <div className="admin__scroll">
          <table>
            <thead><tr><th>Time (IST)</th><th>Who</th><th>Role</th><th>Action</th><th>On</th></tr></thead>
            <tbody>
              {data.entries.map((e) => (
                <tr key={e.id}>
                  <td>{when(e.at)}</td><td>{e.actor_email}</td><td>{e.actor_role}</td>
                  <td>{ACTIONS[e.action] ?? e.action}</td><td>{e.target}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
