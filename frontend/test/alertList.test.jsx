import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import AlertList from '../src/components/AlertList.jsx'

afterEach(cleanup)

test('acknowledges an active alert', () => {
  const onAcknowledge = vi.fn()
  const alert = { id: 7, sensor_id: 1, sensor_name: 'Garia', severity: 'warning', status: 'active', message: 'High AQI', created_at: new Date().toISOString() }
  render(<AlertList alerts={[alert]} now={Date.now()} onSelectSensor={() => {}} onAcknowledge={onAcknowledge} />)
  fireEvent.click(screen.getByText('Acknowledge'))
  expect(onAcknowledge).toHaveBeenCalledWith(7)
})

test('says when there are no alerts', () => {
  render(<AlertList alerts={[]} now={Date.now()} />)
  expect(screen.getByText('No open alerts.')).toBeTruthy()
})