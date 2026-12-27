import { expect, test } from 'vitest'
import { mergeHistoryAndForecast } from '../src/utils/chartData.js'

const row = (ms) => ({ target_time: new Date(ms).toISOString(), aqi_pred: 80, aqi_low: 70, aqi_high: 90 })

test('adds only future forecast hours', () => {
  const { data, hasForecast } = mergeHistoryAndForecast([{ t: 2000, aqi: 50 }], [row(1000), row(5000)], 2000)
  expect(hasForecast).toBe(true)
  expect(data.map((d) => d.t)).toEqual([2000, 5000])
  expect(data[0].anchor).toBe(true)
  expect(data[1].band).toEqual([70, 90])
})

test('works without a forecast', () => {
  expect(mergeHistoryAndForecast([{ t: 1, aqi: 5 }], null, 1).hasForecast).toBe(false)
})