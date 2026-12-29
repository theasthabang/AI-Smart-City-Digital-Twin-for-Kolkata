// Helpers for the signal-timing what-if (components/SimulationPanel.jsx). Pure, so they are easy to test.
// Everything this screen shows is an ESTIMATE from a simplified model with ASSUMED arrival rates (docs/simulation.md).

export const WAIT_CAP_S = 120        // bars stop here, and a longer wait is written "120+ s"
export const SLIDER_MIN_S = 20
export const SLIDER_MAX_S = 60
export const CURRENT_MAIN_GREEN_S = 30 // the plan that is in use now
export const SATURATION_FLOW = 0.5     // vehicles per second of green: a textbook value, not measured
export const MIN_GREEN_S = 10          // each road keeps at least this much green

export const DEFAULTS = { cycle: 90, lost: 10, mainRate: 0.12, crossRate: 0.1 }

// The simulation's road is ONE lane (saturation flow 0.5 vehicles per second), so a count over several lanes is divided.
export const ratePerLane = (count) => Math.round(Math.min(Math.max(count.vehicles / count.duration_s / count.lanes, 0.01), 1) * 100) / 100

// Arrival-rate presets, in vehicles per second. They are ASSUMPTIONS for trying things out, not counts.
export const PRESETS = [
  { id: 'off-peak', label: 'Off-peak', mainRate: 0.06, crossRate: 0.05 },
  { id: 'normal', label: 'Normal', mainRate: 0.12, crossRate: 0.1 },
  { id: 'rush-hour', label: 'Rush hour', mainRate: 0.15, crossRate: 0.12 },
]

// "24.1 s", or "120+ s" when the road is oversaturated (the wait keeps growing) or the wait is 120 s or more.
export function formatWait(seconds, oversaturated = false) {
  if (oversaturated || !Number.isFinite(seconds) || Math.round(seconds * 10) / 10 >= WAIT_CAP_S) return `${WAIT_CAP_S}+ s`
  return `${seconds.toFixed(1)} s`
}

// The length of a bar in percent: 0 to 100, where 100 is the cap of 120 s (and everything above it).
export function barPercent(seconds, oversaturated = false) {
  if (oversaturated) return 100
  if (!Number.isFinite(seconds) || seconds <= 0) return 0
  return Math.min(seconds, WAIT_CAP_S) / WAIT_CAP_S * 100
}

// New minus current in seconds -> words: "4.2 s shorter", "6.0 s longer", "no change".
export function describeDifference(seconds) {
  const rounded = Math.round(Math.abs(seconds) * 10) / 10
  if (!Number.isFinite(seconds) || rounded === 0) return 'no change'
  return `${rounded.toFixed(1)} s ${seconds < 0 ? 'shorter' : 'longer'}`
}

// The longest main green the slider can have: the cross road keeps at least 10 s, and the slider stops at 60.
export const maxMainGreen = (cycle, lost) => Math.min(SLIDER_MAX_S, cycle - lost - MIN_GREEN_S)