import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import SensorList from '../src/components/SensorList.jsx'

afterEach(cleanup)

test('shows a sensor and reports a click', () => {
  const now = Date.now()
  const onSelect = vi.fn()
  const sensor = { id: 1, name: 'Garia', aqi: 202, timestamp: new Date(now).toISOString() }
  render(<SensorList sensors={[sensor]} now={now} selectedId={1} onSelect={onSelect} />)

  const button = screen.getByRole('button')
  expect(button.textContent).toContain('Garia')
  expect(button.textContent).toContain('Poor')
  expect(button.getAttribute('aria-pressed')).toBe('true')
  fireEvent.click(button)
  expect(onSelect).toHaveBeenCalledWith(1)
})