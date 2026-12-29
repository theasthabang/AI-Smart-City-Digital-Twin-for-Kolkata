// @vitest-environment jsdom
// The admin tab and page.
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'

vi.mock('../src/api/client.js', () => ({
  getAdminOverview: () => Promise.resolve({ sensors: 20, sensors_reporting: 18, active_alerts: 2, acknowledged_alerts: 1, newest_reading: null, newest_forecast: null }),
  getAuditLog: () => Promise.resolve({ entries: [{ id: 1, at: '2026-12-29T07:00:00Z', actor_email: 'op@test.in', actor_role: 'operator', action: 'alert.acknowledge', target: 'alert 5' }] }),
}))

import AdminPanel from '../src/components/AdminPanel.jsx'
import AppTabs from '../src/components/AppTabs.jsx'

afterEach(cleanup)

it('offers the Admin tab only when asked to', () => {
  render(<AppTabs active="dashboard" onChange={() => {}} />)
  expect(screen.queryByRole('tab', { name: 'Admin' })).toBeNull()
  cleanup()
  render(<AppTabs active="dashboard" onChange={() => {}} showAdmin />)
  expect(screen.getByRole('tab', { name: 'Admin' })).toBeTruthy()
})

it('shows the summary and who changed what', async () => {
  render(<AdminPanel />)
  expect(await screen.findByText('18 of 20')).toBeTruthy()
  expect(screen.getByText('op@test.in')).toBeTruthy()
  expect(screen.getByText('Acknowledged')).toBeTruthy()
})
