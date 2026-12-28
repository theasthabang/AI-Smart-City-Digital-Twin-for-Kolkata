// ============================================================================
// THE ONE PLACE where coordinate order is flipped.
//   GeoJSON (our API, PostGIS):  [lng, lat]
//   Leaflet:                     [lat, lng]
// Everything after this file only sees `position`, already in Leaflet order.
// ============================================================================
export function toLeafletPosition([lng, lat]) {
  return [lat, lng]
}

// Turn one GeoJSON Feature from GET /sensors/latest into the flat object the UI uses.
export function featureToSensor(feature) {
  const p = feature.properties
  return {
    id: feature.id,
    name: p.name,
    type: p.type,
    aqi: p.aqi,              // null if the sensor has no readings yet
    pm25: p.pm25,
    temperature: p.temperature,
    timestamp: p.timestamp,  // UTC ISO string, or null
    position: toLeafletPosition(feature.geometry.coordinates),
  }
}