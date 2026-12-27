import { expect, test } from 'vitest'
import { formatAqi, getAqiCategory } from '../src/utils/aqi.js'

test('CPCB band limits', () => {
  const labels = [50, 51, 101, 201, 301, 401].map((v) => getAqiCategory(v).label)
  expect(labels).toEqual(['Good', 'Satisfactory', 'Moderately polluted', 'Poor', 'Very poor', 'Severe'])
})

test('formats values', () => {
  expect(formatAqi(99.6)).toBe('100')
  expect(formatAqi(501)).toBe('500+')
})