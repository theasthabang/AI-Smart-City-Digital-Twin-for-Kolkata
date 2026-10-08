import { memo, useEffect, useRef, useState } from 'react'
import { MapContainer, TileLayer, CircleMarker, Popup, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css' // without this the tiles render scrambled
import { getSensorStatus } from '../utils/sensors.js'

const KOLKATA_CENTER = [22.5726, 88.3639] // [lat, lng]: Leaflet order

// CARTO basemaps now need a free API key (https://carto.com/basemaps/apikey): without it every tile is
// stamped "API KEY REQUIRED". Put the key in frontend/.env as VITE_CARTO_KEY. Without a key we fall back
// to the standard OpenStreetMap tiles, softened with CSS (.basemap-muted in map.css).
const CARTO_KEY = import.meta.env.VITE_CARTO_KEY

// Leaflet draws on an SVG and needs real color strings, so read the two non-AQI colors from the
// design tokens (tokens.css) instead of repeating hex values here. The fallbacks only matter in tests.
const cssVar = (name, fallback) =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback

// Zoom the map to fit all sensors, but only the FIRST time data arrives
// (otherwise it would jump back every 5 seconds while the user is panning).
function FitOnce({ sensors }) {
  const map = useMap()
  const done = useRef(false)
  useEffect(() => {
    if (!done.current && sensors?.length) {
      map.fitBounds(sensors.map((s) => s.position), { padding: [40, 40] })
      done.current = true
    }
  }, [sensors, map])
  return null
}

// On narrow screens the bottom sheet grows and shrinks the map's box. Leaflet only notices window
// resizes, so tell it whenever its own container changes size.
function ResizeWatcher() {
  const map = useMap()
  useEffect(() => {
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => map.invalidateSize())
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map])
  return null
}

// One marker. Wrapped in memo with only simple props, so when a batch arrives only the sensors whose
// reading actually changed (a new `sensor` object) re-render; the other markers are skipped.
const SensorMarker = memo(function SensorMarker({ sensor, color, stale, label, selected, outline, accent, onSelect }) {
  // Brief dip in opacity when a new reading arrives; the CSS transition (.sensor-marker) eases it back.
  const [dim, setDim] = useState(false)
  const seen = useRef(sensor.timestamp)
  useEffect(() => {
    if (seen.current === sensor.timestamp) return
    seen.current = sensor.timestamp
    setDim(true)
    const id = setTimeout(() => setDim(false), 50)
    return () => clearTimeout(id)
  }, [sensor.timestamp])

  return (
    <CircleMarker
      center={sensor.position} // already [lat, lng] (flipped once, in utils/geo.js)
      radius={selected ? 10 : 7}
      pathOptions={{
        className: 'sensor-marker',
        color: selected ? accent : outline, // thin white outline; the selected one is larger with a navy outline
        weight: selected ? 3 : 1.5,
        fillColor: color,
        fillOpacity: stale || dim ? 0.55 : 0.9,
      }}
      eventHandlers={{ click: () => onSelect(sensor.id) }}
    >
      <Popup>
        <strong>{sensor.name}</strong>
        <br />
        {stale ? 'No recent reading' : `AQI: ${Math.round(sensor.aqi)} (${label})`}
      </Popup>
    </CircleMarker>
  )
})

export default function MapView({ sensors, loading, error, now, selectedId, onSelect }) {
  // Messages shown on top of the map while there is nothing to draw.
  let message = null
  if (!sensors && loading) message = 'Loading sensors…'
  else if (!sensors && error) message = `Couldn't load sensors. ${error}`
  else if (sensors && sensors.length === 0) message = 'No sensors found. Did db/init.sql run?'

  const outline = cssVar('--marker-outline', '#FFFFFF')
  const accent = cssVar('--accent', '#1E3A5F')

  return (
    <>
      <MapContainer className="map" center={KOLKATA_CENTER} zoom={11}>
        {CARTO_KEY ? (
          // CARTO Positron: a light, quiet basemap. Both attributions are required by the terms.
          <TileLayer
            url={`https://{s}.basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png?key=${CARTO_KEY}`}
            subdomains="abcd"
            maxZoom={20}
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
          />
        ) : (
          <TileLayer
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            maxZoom={19}
            className="basemap-muted"
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          />
        )}
        <FitOnce sensors={sensors} />
        <ResizeWatcher />

        {(sensors ?? []).map((sensor) => {
          const status = getSensorStatus(sensor, now) // grey if stale, else the AQI band color
          return (
            <SensorMarker
              key={sensor.id}
              sensor={sensor}
              color={status.color}
              stale={status.stale}
              label={status.label}
              selected={sensor.id === selectedId}
              outline={outline}
              accent={accent}
              onSelect={onSelect}
            />
          )
        })}
      </MapContainer>

      {message && (
        <div className={`map-message${error && !sensors ? ' map-message--error' : ''}`} role={error ? 'alert' : 'status'}>
          {message}
        </div>
      )}
    </>
  )
}