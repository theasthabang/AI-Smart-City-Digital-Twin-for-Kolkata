// The ONLY place AQI colors and bands are defined. MapView, Legend and the panel all read from here.
// Bands are checked in order; `max` is the highest AQI value that belongs to the band.
// Slightly desaturated so they stay readable without shouting; they are the only saturated colors on screen.
export const AQI_BANDS = [
  { max: 50,       label: 'Good',      range: '0–50',    color: '#4E9F6D' }, // green
  { max: 100,      label: 'Moderate',  range: '51–100',  color: '#D9B84A' }, // yellow
  { max: 200,      label: 'Poor',      range: '101–200', color: '#DE8F45' }, // orange
  { max: 300,      label: 'Very poor', range: '201–300', color: '#C65454' }, // red
  { max: Infinity, label: 'Severe',    range: '301+',    color: '#7A2433' }, // dark red
]

// Grey: used for a sensor whose newest reading is older than 2 minutes (or that has none).
export const STALE_COLOR = '#9AA1AC'

export function getAqiCategory(aqi) {
  // First band whose max is >= aqi. Infinity guarantees the last band always matches.
  const band = AQI_BANDS.find((b) => aqi <= b.max)
  return { label: band.label, color: band.color }
}