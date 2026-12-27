import { describe, expect, it } from 'vitest'
import { PRESETS, barPercent, describeDifference, formatWait, maxMainGreen } from '../src/utils/simulation.js'

describe('formatWait', () => {
  it('writes seconds with one decimal', () => {
    expect(formatWait(24.07)).toBe('24.1 s')
    expect(formatWait(0)).toBe('0.0 s')
    expect(formatWait(119.9)).toBe('119.9 s')
  })
  it('writes "120+ s" for an oversaturated road, whatever the number is', () => {
    expect(formatWait(6.9, true)).toBe('120+ s')
    expect(formatWait(165.4, true)).toBe('120+ s')
  })
  it('writes "120+ s" from 120 seconds on, and for a number that is not a number', () => {
    expect(formatWait(120)).toBe('120+ s')
    expect(formatWait(119.96)).toBe('120+ s')        // it would round to 120.0
    expect(formatWait(300)).toBe('120+ s')
    expect(formatWait(NaN)).toBe('120+ s')
  })
})

describe('barPercent', () => {
  it('is the share of 120 s, and stops at 100', () => {
    expect(barPercent(0)).toBe(0)
    expect(barPercent(60)).toBe(50)
    expect(barPercent(120)).toBe(100)
    expect(barPercent(500)).toBe(100)
  })
  it('is full for an oversaturated road and empty for nonsense', () => {
    expect(barPercent(6.9, true)).toBe(100)
    expect(barPercent(-3)).toBe(0)
    expect(barPercent(NaN)).toBe(0)
  })
})

describe('describeDifference', () => {
  it('says shorter for a negative number (new minus current) and longer for a positive one', () => {
    expect(describeDifference(-4.21)).toBe('4.2 s shorter')
    expect(describeDifference(11.6)).toBe('11.6 s longer')
    expect(describeDifference(-17.38)).toBe('17.4 s shorter')
  })
  it('says no change when it rounds to nothing', () => {
    expect(describeDifference(0)).toBe('no change')
    expect(describeDifference(0.04)).toBe('no change')
    expect(describeDifference(-0.04)).toBe('no change')
    expect(describeDifference(NaN)).toBe('no change')
  })
})

describe('slider range and presets', () => {
  it('the slider stops at 60, or earlier when the cross road would get less than 10 s', () => {
    expect(maxMainGreen(90, 10)).toBe(60)
    expect(maxMainGreen(60, 10)).toBe(40)
    expect(maxMainGreen(180, 0)).toBe(60)
  })
  it('the presets only hold arrival rates, and Normal is the default', () => {
    expect(PRESETS.map((p) => p.label)).toEqual(['Off-peak', 'Normal', 'Rush hour'])
    for (const p of PRESETS) expect(Object.keys(p).sort()).toEqual(['crossRate', 'id', 'label', 'mainRate'])
    expect(PRESETS[1]).toMatchObject({ mainRate: 0.12, crossRate: 0.1 })
    expect(PRESETS[0].mainRate).toBeLessThan(PRESETS[1].mainRate)
    expect(PRESETS[2].mainRate).toBeGreaterThan(PRESETS[1].mainRate)
  })
})