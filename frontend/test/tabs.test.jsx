// @vitest-environment jsdom
// The header tabs "Dashboard" and "Simulation", with the roles and states of the ARIA tabs pattern.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'

vi.mock('../src/hooks/useAuth.js', () => ({
  useAuth: () => ({ email: 'op@test.in', role: 'operator', isStaff: true, signIn: () => null, signOut: () => {} }),
}))

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div>{children}</div>,
  TileLayer: () => null,
  Popup: ({ children }) => <div>{children}</div>,
  useMap: () => ({ fitBounds: () => {}, panTo: () => {} }),
  Marker: ({ icon, title }) => <span data-testid="marker" data-name={title} data-html={icon.options.html} />,
}))
vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }) => <div>{children}</div>,
  ComposedChart: ({ children }) => <div>{children}</div>,
  XAxis: () => null, YAxis: () => null, CartesianGrid: () => null, Tooltip: () => null, Line: () => null, Area: () => null, ReferenceLine: () => null,
}))

import App from '../src/App.jsx'

const SIMULATION_ANSWER = {
  estimate: true, estimate_note: 'ESTIMATE', recommended_main_green_s: 44, recommended_weighted_average_wait_s: 19.85, recommended_oversaturated: false,
  difference: { main_wait_s: -17.38, cross_wait_s: 11.61, weighted_average_wait_s: -4.2 },
  assumptions: ['The arrival rates are assumptions entered by the user, not counts.'],
  current: { main_green_s: 30, cross_green_s: 50, main_wait_s: 34.03, cross_wait_s: 12.12, weighted_average_wait_s: 24.07, main_degree_of_saturation: 0.72, cross_degree_of_saturation: 0.36, main_oversaturated: false, cross_oversaturated: false, oversaturated: false },
  new: { main_green_s: 30, cross_green_s: 50, main_wait_s: 34.03, cross_wait_s: 12.12, weighted_average_wait_s: 24.07, main_degree_of_saturation: 0.72, cross_degree_of_saturation: 0.36, main_oversaturated: false, cross_oversaturated: false, oversaturated: false },
}

let requests
beforeEach(() => {
  requests = []
  vi.stubGlobal('WebSocket', class { close() {} })
  vi.stubGlobal('fetch', vi.fn((url, init) => {
    requests.push({ url: String(url), method: init?.method ?? 'GET', body: init?.body })
    const u = String(url)
    const body = u.endsWith('/simulate') ? SIMULATION_ANSWER
      : u.includes('/alerts') ? { server_time: new Date().toISOString(), alerts: [] }
      : u.includes('/history') || u.includes('/forecast') ? []
      : { type: 'FeatureCollection', server_time: new Date().toISOString(), features: [] }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) })
  }))
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const tab = (name) => screen.getByRole('tab', { name })
const selected = () => screen.getAllByRole('tab').filter((t) => t.getAttribute('aria-selected') === 'true').map((t) => t.textContent)

describe('header tabs', () => {
  it('has a tablist with the tabs Dashboard and Simulation, and Dashboard is selected', async () => {
    render(<App />)
    expect(screen.getByRole('tablist', { name: 'Views' })).toBeTruthy()
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Dashboard', 'Simulation'])
    expect(selected()).toEqual(['Dashboard'])
    await act(async () => {})
  })

  it('every tab controls a tabpanel that is labelled by the tab, and only the selected one is shown', async () => {
    render(<App />)
    for (const name of ['Dashboard', 'Simulation']) {
      const panel = document.getElementById(tab(name).getAttribute('aria-controls'))
      expect(panel.getAttribute('role')).toBe('tabpanel')
      expect(panel.getAttribute('aria-labelledby')).toBe(tab(name).id)
    }
    expect(document.getElementById('panel-dashboard').hidden).toBe(false)
    expect(document.getElementById('panel-simulation').hidden).toBe(true)
    expect(screen.queryByRole('tabpanel', { name: 'Simulation' })).toBeNull()      // a hidden panel is not in the accessibility tree
    await act(async () => {})
  })

  it('only the selected tab is a tab stop (the others are reached with the arrow keys)', async () => {
    render(<App />)
    expect(tab('Dashboard').tabIndex).toBe(0)
    expect(tab('Simulation').tabIndex).toBe(-1)
    fireEvent.click(tab('Simulation'))
    expect(tab('Dashboard').tabIndex).toBe(-1)
    expect(tab('Simulation').tabIndex).toBe(0)
    await act(async () => {})
  })

  it('clicking Simulation selects it, shows its panel and hides the dashboard', async () => {
    render(<App />)
    fireEvent.click(tab('Simulation'))
    expect(selected()).toEqual(['Simulation'])
    expect(document.getElementById('panel-simulation').hidden).toBe(false)
    expect(document.getElementById('panel-dashboard').hidden).toBe(true)
    expect(screen.getByRole('heading', { name: 'Signal timing what-if' })).toBeTruthy()
    fireEvent.click(tab('Dashboard'))
    expect(selected()).toEqual(['Dashboard'])
    expect(document.getElementById('panel-simulation').hidden).toBe(true)
    await act(async () => {})
  })

  it('the arrow keys, Home and End move between the tabs, select them and move the focus', async () => {
    render(<App />)
    act(() => tab('Dashboard').focus())
    fireEvent.keyDown(tab('Dashboard'), { key: 'ArrowRight' })
    expect(selected()).toEqual(['Simulation']) 
    expect(document.activeElement).toBe(tab('Simulation'))
    fireEvent.keyDown(tab('Simulation'), { key: 'ArrowRight' })                    // from the last tab to the first
    expect(selected()).toEqual(['Dashboard'])
    fireEvent.keyDown(tab('Dashboard'), { key: 'ArrowLeft' })                      // from the first tab to the last
    expect(selected()).toEqual(['Simulation'])
    fireEvent.keyDown(tab('Simulation'), { key: 'Home' })
    expect(selected()).toEqual(['Dashboard'])
    fireEvent.keyDown(tab('Dashboard'), { key: 'End' })
    expect(selected()).toEqual(['Simulation'])
    expect(document.activeElement).toBe(tab('Simulation'))
    fireEvent.keyDown(tab('Simulation'), { key: 'a' })                             // other keys do nothing
    expect(selected()).toEqual(['Simulation'])
    await act(async () => {})
  })

  it('the simulation does not ask the API until it is opened, and then asks once (a POST)', async () => {
    vi.useFakeTimers()
    try {
      render(<App />)
      await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
      expect(requests.filter((r) => r.url.endsWith('/simulate'))).toHaveLength(0)
      fireEvent.click(tab('Simulation'))
      await act(async () => { await vi.advanceTimersByTimeAsync(300) })
      const posts = requests.filter((r) => r.url.endsWith('/simulate'))
      expect(posts).toHaveLength(1)
      expect(posts[0].method).toBe('POST')
      expect(JSON.parse(posts[0].body)).toEqual({ main_green_s: 30, current_main_green_s: 30, cycle_s: 90, lost_s: 10, main_rate: 0.12, cross_rate: 0.1, saturation_flow: 0.5 })
      expect(screen.getByText('Suggested main green: 44 s (estimate)')).toBeTruthy()
    } finally {
      vi.useRealTimers()
    }
  })

  it('the dashboard stays as it was: it is only hidden, so the map and the live data keep their state', async () => {
    render(<App />)
    await act(async () => {})
    fireEvent.click(tab('Simulation'))
    fireEvent.click(tab('Dashboard'))
    expect(screen.getByLabelText('City summary')).toBeTruthy()
    expect(screen.getByRole('heading', { name: /^Alerts/ })).toBeTruthy()
    expect(screen.getByRole('heading', { name: /^Sensors/ })).toBeTruthy()
  })

  it('"Skip to sensor list" is the first tab stop on the dashboard and is not offered on the simulation tab', async () => {
    const { container } = render(<App />)
    const first = () => container.querySelectorAll('a[href], button, [tabindex]:not([tabindex="-1"])')[0]
    expect(first().textContent).toBe('Skip to sensor list')
    fireEvent.click(tab('Simulation'))
    expect(screen.queryByText('Skip to sensor list')).toBeNull()
    await act(async () => {})
  })
})