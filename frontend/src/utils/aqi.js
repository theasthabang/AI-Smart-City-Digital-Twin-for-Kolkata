export const AQI_BANDS = [
  { id: 'good', max: 50, label: 'Good', range: '0–50', color: '#4E9F6D', tint: '#E8F5EC', textColor: '#166534', advice: 'Air quality is fine for outdoor activity.' },
  { id: 'satisfactory', max: 100, label: 'Satisfactory', range: '51–100', color: '#8DB255', tint: '#F0F6E4', textColor: '#3F6212', advice: 'Sensitive people may feel minor breathing discomfort.' },
  { id: 'moderate', max: 200, label: 'Moderately polluted', range: '101–200', color: '#D9B84A', tint: '#FBF4DC', textColor: '#854D0E', advice: 'People with lung or heart disease should limit long outdoor effort.' },
  { id: 'poor', max: 300, label: 'Poor', range: '201–300', color: '#DE8F45', tint: '#FCEEDF', textColor: '#9A3412', advice: 'Reduce long or heavy outdoor activity.' },
  { id: 'very-poor', max: 400, label: 'Very poor', range: '301–400', color: '#C65454', tint: '#FBEAEA', textColor: '#991B1B', advice: 'Avoid outdoor exercise.' },
  { id: 'severe', max: Infinity, label: 'Severe', range: '401–500', color: '#7A2433', tint: '#F5E1E5', textColor: '#7A2433', advice: 'Stay indoors as much as possible.' },
]

export const STALE_COLOR = '#9AA1AC'

export const STALE_CATEGORY = {
  id: 'stale', label: 'Stale', color: STALE_COLOR, tint: '#EEF0F3', textColor: '#4B5563',
  advice: 'No recent reading from this sensor.',
}

export const formatAqi = (aqi) => (aqi > 500 ? '500+' : String(Math.round(aqi)))

export const getAqiCategory = (aqi) => AQI_BANDS.find((band) => Math.round(aqi) <= band.max)