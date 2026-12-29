// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'

const sim = vi.hoisted(() => ({ state: { result: null, loading: false, error: null }, calls: [] }))
vi.mock('../src/hooks/useSimulation.js', () => ({
  useSimulation: (inputs) => { sim.calls.push(inputs); return sim.state },
}))

import SimulationPanel from '../src/components/SimulationPanel.jsx'

const plan = (over) => ({
  main_green_s: 30, cross_green_s: 50, main_wait_s: 34.03, cross_wait_s: 12.12, weighted_average_wait_s: 24.07,
  main_degree_of_saturation: 0.72, cross_degree_of_saturation: 0.36, main_oversaturated: false, cross_oversaturated: false,
  oversaturated: false, ...over,
})
// What POST /simulate answers for main green 45 with the default inputs.
const RESULT = {
  estimate: true,
  estimate_note: 'This is an ESTIMATE ...',
  current: plan(),
  new: plan({ main_green_s: 45, cross_green_s: 35, main_wait_s: 16.65, cross_wait_s: 23.73, weighted_average_wait_s: 19.87, main_degree_of_saturation: 0.48, cross_degree_of_saturation: 0.514 }),
  difference: { main_wait_s: -17.38, cross_wait_s: 11.61, weighted_average_wait_s: -4.2 },
  recommended_main_green_s: 44, recommended_weighted_average_wait_s: 19.85, recommended_oversaturated: false,
  assumptions: ['The arrival rates are assumptions entered by the user, not counts.', 'A simplified textbook model, not calibrated against real traffic.'],
}
const show = (result = RESULT, extra = {}) => { sim.state = { result, loading: false, error: null, ...extra }; return render(<SimulationPanel />) }
const card = (title) => screen.getByRole('heading', { name: title, level: 3 }).closest('article')
const lastInputs = () => sim.calls.at(-1)
const slider = () => screen.getByLabelText('Main road green time')

beforeEach(() => { sim.calls = []; sim.state = { result: null, loading: false, error: null } })
afterEach(cleanup)

describe('SimulationPanel: honesty', () => {
  it('says Estimate and that the arrival rates are assumptions', () => {
    show()
    expect(screen.getByText('Estimate')).toBeTruthy()                              // the chip
    expect(screen.getAllByText(/simplified textbook model/).length).toBeGreaterThan(0)   // in the intro, and in the assumptions
    expect(screen.getAllByText(/assumptions/).length).toBeGreaterThan(0)
    expect(screen.getByText(/There is no live counting/)).toBeTruthy()
    expect(screen.getAllByText(/\(estimate\)/).length).toBeGreaterThanOrEqual(3)   // the cards say "(estimate)" too
  })

  it('shows the assumptions list from the answer', () => {
    show()
    const list = within(screen.getByRole('heading', { name: 'Assumptions' }).closest('section')).getAllByRole('listitem')
    expect(list.map((li) => li.textContent)).toEqual(RESULT.assumptions)
  })

  it('still says it is an estimate while loading, and when it failed', () => {
    show(null, { loading: true })
    expect(screen.getByText('Calculating the estimate…')).toBeTruthy()
    expect(screen.getByText('Estimate')).toBeTruthy()
    cleanup()
    show(null, { error: 'The API refused the inputs: cycle_s too small' })
    expect(screen.getByText(/Couldn't calculate the estimate\. The API refused the inputs/)).toBeTruthy()
    expect(screen.getByText('Estimate')).toBeTruthy()
  })
})

describe('SimulationPanel: the slider', () => {
  it('is labelled, goes from 20 to 60 in steps of 1, and shows its value and the cross road green', () => {
    show()
    expect(slider().type).toBe('range')
    expect([slider().min, slider().max, slider().step, slider().value]).toEqual(['20', '60', '1', '30'])
    expect(slider().getAttribute('aria-valuetext')).toBe('30 seconds')
    expect(screen.getByText('30 s').tagName).toBe('OUTPUT')
    expect(screen.getByText(/Cross road green: 50 s/)).toBeTruthy()
  })

  it('moving it updates the value, the cross road green and the request', () => {
    show()
    fireEvent.change(slider(), { target: { value: '45' } })
    expect(screen.getByText('45 s').tagName).toBe('OUTPUT')
    expect(screen.getByText(/Cross road green: 35 s/)).toBeTruthy()
    expect(lastInputs()).toMatchObject({ main_green_s: 45, current_main_green_s: 30, cycle_s: 90, lost_s: 10, main_rate: 0.12, cross_rate: 0.1, saturation_flow: 0.5 })
  })
})

describe('SimulationPanel: results', () => {
  it('shows the current plan, the plan with the change and the difference', () => {
    show()
    expect(within(card('Current plan')).getByText('24.1 s')).toBeTruthy()
    expect(within(card('Current plan')).getByText(/Main green 30 s, cross green 50 s/)).toBeTruthy()
    expect(within(card('Current plan')).getByText('34.0 s (saturation 0.72)')).toBeTruthy()
    expect(within(card('Current plan')).getByText('12.1 s (saturation 0.36)')).toBeTruthy()
    expect(within(card('With your change')).getByText('19.9 s')).toBeTruthy()
    expect(within(card('With your change')).getByText(/Main green 45 s, cross green 35 s/)).toBeTruthy()
  })

  it('says "X s shorter" when the new plan is better, per road as well', () => {
    show()
    const diff = card('Difference')
    expect(within(diff).getByText('4.2 s shorter')).toBeTruthy()
    expect(within(diff).getByText('17.4 s shorter')).toBeTruthy()      // the main road
    expect(within(diff).getByText('11.6 s longer')).toBeTruthy()       // the cross road pays for it
  })

  it('says "X s longer" when the new plan is worse, and "no change" when it is the same', () => {
    show({ ...RESULT, difference: { main_wait_s: 8, cross_wait_s: -3, weighted_average_wait_s: 6.04 } })
    expect(within(card('Difference')).getByText('6.0 s longer')).toBeTruthy()
    cleanup()
    show({ ...RESULT, difference: { main_wait_s: 0, cross_wait_s: 0, weighted_average_wait_s: 0 } })
    expect(within(card('Difference')).getAllByText('no change')).toHaveLength(3)    // the weighted average, the main road, the cross road
  })

  it('writes "120+ s" for an oversaturated road, in the card and beside its bar, and says why', () => {
    const over = plan({ main_green_s: 20, cross_green_s: 60, main_wait_s: 165.4, cross_wait_s: 6.89, weighted_average_wait_s: 93.3,
      main_degree_of_saturation: 1.08, cross_degree_of_saturation: 0.3, main_oversaturated: true, oversaturated: true })
    show({ ...RESULT, new: over, difference: { main_wait_s: 131.4, cross_wait_s: -5.2, weighted_average_wait_s: 69.3 } })
    const next = card('With your change')
    expect(within(next).getByText('120+ s (saturation 1.08)')).toBeTruthy()       // the main road
    expect(within(next).getByText('6.9 s (saturation 0.30)')).toBeTruthy()         // the cross road is fine
    expect(within(next).getByText('Oversaturated: demand is above capacity')).toBeTruthy()
    const mainRow = screen.getByRole('heading', { name: 'Main road', level: 4 }).parentElement
    expect(within(mainRow).getByText('120+ s')).toBeTruthy()                       // text beside the bar, not only the bar
    expect(within(mainRow).getByText('34.0 s')).toBeTruthy()
    expect(within(card('Difference')).getByText(/oversaturated in one of the plans/)).toBeTruthy()
  })

  it('draws a before and an after bar for the main road, the cross road and the weighted average, with the values as text', () => {
    show()
    const section = screen.getByRole('heading', { name: /Estimated average wait/ }).closest('section')
    expect(within(section).getAllByRole('heading', { level: 4 }).map((h) => h.textContent)).toEqual(['Main road', 'Cross road', 'Weighted average'])
    expect(within(section).getAllByText('Current')).toHaveLength(3)
    expect(within(section).getAllByText('With your change')).toHaveLength(3)
    const weighted = screen.getByRole('heading', { name: 'Weighted average' }).parentElement
    expect(within(weighted).getByText('24.1 s')).toBeTruthy()
    expect(within(weighted).getByText('19.9 s')).toBeTruthy()
    const fills = section.querySelectorAll('.sim-bar__fill')
    expect(fills[4].style.width).toBe(`${24.07 / 120 * 100}%`)                      // the 120 s cap is the full width
  })
})

describe('SimulationPanel: the suggestion', () => {
  it('shows the suggested main green as an estimate, and a button that moves the slider', () => {
    show()
    expect(screen.getByText('Suggested main green: 44 s (estimate)')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Use 44 s' }))
    expect(slider().value).toBe('44')
    expect(lastInputs().main_green_s).toBe(44)
    expect(screen.queryByRole('button', { name: /^Use / })).toBeNull()             // already there
    expect(screen.getByText(/Your slider is already there/)).toBeTruthy()
  })

  it('offers the closest value the slider allows when the suggestion is outside 20 to 60', () => {
    show({ ...RESULT, recommended_main_green_s: 70 })
    expect(screen.getByText('Suggested main green: 70 s (estimate)')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Use 60 s' }))
    expect(slider().value).toBe('60')
    expect(screen.getByText(/The slider only goes to 60 s/)).toBeTruthy()
    cleanup()
    show({ ...RESULT, recommended_main_green_s: 12 })
    expect(screen.getByRole('button', { name: 'Use 20 s' })).toBeTruthy()
  })

  it('warns when even the suggested plan has an oversaturated road', () => {
    show({ ...RESULT, recommended_oversaturated: true })
    expect(screen.getByText(/more green time cannot fix too many vehicles/)).toBeTruthy()
  })
})

describe('SimulationPanel: Advanced', () => {
  it('is collapsed at first', () => {
    show()
    expect(screen.getByText('Advanced').closest('details').open).toBe(false)
  })

  it('has presets that only set the arrival rates, and says they are assumptions', () => {
    show()
    expect(screen.getByText(/presets set only the two arrival rates/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Normal' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Rush hour' }))
    expect(screen.getByRole('button', { name: 'Rush hour' }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('button', { name: 'Normal' }).getAttribute('aria-pressed')).toBe('false')
    expect(lastInputs()).toMatchObject({ main_rate: 0.15, cross_rate: 0.12, cycle_s: 90, lost_s: 10, main_green_s: 30 }) // nothing else changed
    fireEvent.click(screen.getByRole('button', { name: 'Off-peak' }))
    expect(screen.getByLabelText(/Main road arrivals/).value).toBe('0.06')
    expect(screen.getByLabelText(/Cross road arrivals/).value).toBe('0.05')
  })

  it('accepts a valid number, and refuses an invalid one while the last valid value stays in use', () => {
    show()
    fireEvent.change(screen.getByLabelText(/Cycle length/), { target: { value: '5' } })
    expect(screen.getByText('Enter a whole number from 40 to 180.')).toBeTruthy()
    expect(screen.getByLabelText(/Cycle length/).getAttribute('aria-invalid')).toBe('true')
    expect(lastInputs().cycle_s).toBe(90)
    fireEvent.change(screen.getByLabelText(/Cycle length/), { target: { value: '120' } })
    expect(lastInputs().cycle_s).toBe(120)
    expect(screen.queryByText(/Enter a whole number/)).toBeNull()
    fireEvent.change(screen.getByLabelText(/Main road arrivals/), { target: { value: '2' } })
    expect(screen.getByText('Enter a number from 0.01 to 1.')).toBeTruthy()
    expect(lastInputs().main_rate).toBe(0.12)
  })

  it('keeps room for the slider: a short cycle shortens it, and cycle minus lost time must stay at 30 s or more', () => {
    show()
    fireEvent.change(screen.getByLabelText(/Cycle length/), { target: { value: '60' } })
    expect(slider().max).toBe('40')                                                   // 60 - 10 lost - 10 for the cross road
    fireEvent.change(screen.getByLabelText(/Cycle length/), { target: { value: '40' } })
    expect(slider().max).toBe('20')                                                   // the shortest possible: the slider is one value wide
    fireEvent.change(screen.getByLabelText(/Lost time/), { target: { value: '15' } })  // 40 - 15 = 25 is less than 30
    expect(screen.getByText(/Cycle minus lost time must be at least 30 s/)).toBeTruthy()
    expect(lastInputs()).toMatchObject({ cycle_s: 40, lost_s: 10, main_green_s: 20 })  // the last valid value is still in use
    fireEvent.change(screen.getByLabelText(/Lost time/), { target: { value: '10' } })
    expect(screen.queryByText(/Cycle minus lost time must be/)).toBeNull()
  })

  it('the number boxes are labelled with their unit', () => {
    show()
    expect(screen.getByLabelText('Main road arrivals (assumed) (vehicles per second)')).toBeTruthy()
    expect(screen.getByLabelText('Cycle length (seconds)')).toBeTruthy()
    expect(screen.getByLabelText('Lost time per cycle (seconds)')).toBeTruthy()
  })
})

describe('SimulationPanel: the video count', () => {
  it('says where it came from, and fills only the main road, per lane', () => {
    show()
    expect(screen.getByText(/It is not Kolkata traffic/)).toBeTruthy()
    const button = screen.getByRole('button', { name: 'Fill from video count' })
    expect(button.getAttribute('aria-pressed')).toBe('false')
    fireEvent.click(button)
    expect(lastInputs().main_rate).toBe(0.2)      // 27 vehicles / 44.2 s / 3 lanes
    expect(lastInputs().cross_rate).toBe(0.1)
    expect(button.getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByLabelText(/Main road arrivals \(from video\)/)).toBeTruthy()
  })
})
