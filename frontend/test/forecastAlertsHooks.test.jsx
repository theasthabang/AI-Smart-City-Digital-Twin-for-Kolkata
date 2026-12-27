import { cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { useAlerts } from '../src/hooks/useAlerts.js'
import { useForecast } from '../src/hooks/useForecast.js'

vi.mock('../src/api/client.js', () => ({
  getForecast: vi.fn(async () => [{ aqi_pred: 80 }]),
  getAlerts: vi.fn(async () => ({ server_time: new Date().toISOString(), alerts: [{ id: 1 }] })),
  acknowledgeAlert: vi.fn(),
}))
afterEach(cleanup)

test('loads the forecast of a sensor', async () => {
  const { result } = renderHook(() => useForecast(1))
  await waitFor(() => expect(result.current.data).toEqual([{ aqi_pred: 80 }]))
})

test('loads the alerts', async () => {
  const { result } = renderHook(() => useAlerts())
  await waitFor(() => expect(result.current.alerts).toEqual([{ id: 1 }]))
})