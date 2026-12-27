import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import AqiChart from '../src/components/AqiChart.jsx'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }) => <div>{children}</div>,
  ComposedChart: () => <div />,
  Area: () => null, Line: () => null, Tooltip: () => null, XAxis: () => null, YAxis: () => null,
}))
afterEach(cleanup)

test('says when there is no forecast', () => {
  render(<AqiChart points={[{ t: 1000, aqi: 50 }]} forecast={{ data: [] }} now={1000} sensorName="Garia" />)
  expect(screen.getByText(/No forecast yet/)).toBeTruthy()
})

test('mentions the forecast when there is one', () => {
  const data = [{ target_time: new Date(5000).toISOString(), aqi_pred: 80 }]
  render(<AqiChart points={[{ t: 1000, aqi: 50 }]} forecast={{ data }} now={1000} sensorName="Garia" />)
  expect(screen.getByText(/Dashed line/)).toBeTruthy()
})