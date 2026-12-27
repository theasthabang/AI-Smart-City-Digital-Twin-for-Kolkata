import { expect, test } from 'vitest'
import { serverNow, syncClock } from '../src/utils/time.js'

test('follows the server clock and ignores bad values', () => {
  syncClock(new Date(Date.now() + 60_000).toISOString())
  syncClock('not a date')
  expect(Math.abs(serverNow() - Date.now() - 60_000)).toBeLessThan(1000)
})