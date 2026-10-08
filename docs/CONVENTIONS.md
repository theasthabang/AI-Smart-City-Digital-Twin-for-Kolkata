# Conventions

## Coordinates: (lng, lat) vs (lat, lng)

| Where                         | Order        |
|-------------------------------|--------------|
| PostGIS `ST_MakePoint(x, y)`  | **lng, lat** |
| GeoJSON `coordinates`         | **lng, lat** |
| API responses (backend)       | **lng, lat** (GeoJSON, never swapped) |
| Leaflet / react-leaflet       | **lat, lng** |

Rule: the swap happens in as few places as possible.

- Prototype (hardcoded data): sensors have named `lat` / `lng` fields, and
  `MapView.jsx` builds Leaflet's `[lat, lng]` pair explicitly (`toLatLng`).
- With the real API (GeoJSON, `[lng, lat]`): convert once, in one helper, when the
  data arrives, e.g. `const toLeaflet = ([lng, lat]) => [lat, lng]`.

Sanity check: Kolkata is ~ lng 88.3, lat 22.5. If a marker lands in the
Indian Ocean or Antarctica, the order got swapped somewhere.

## Time

- Store everything as `TIMESTAMPTZ` (UTC). DB server and DB sessions run in UTC.
- API accepts only timezone-aware timestamps (e.g. `2026-10-02T10:00:00Z`) and converts to UTC.
- API returns UTC. Convert to IST (Asia/Kolkata) only at display time in the frontend.
