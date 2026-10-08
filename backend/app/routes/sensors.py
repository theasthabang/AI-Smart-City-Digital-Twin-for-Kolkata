import json
from datetime import timezone

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from ..db import engine
from ..schemas import ReadingsBulk

router = APIRouter(tags=["sensors"])


def _feature(row, properties: dict) -> dict:
    """Build one GeoJSON Feature. GeoJSON coordinates are [lng, lat]; we never swap them here."""
    return {
        "type": "Feature",
        "id": row["id"],
        # ST_AsGeoJSON returns text like '{"type":"Point","coordinates":[88.35,22.55]}'
        "geometry": json.loads(row["geometry"]),
        "properties": properties,
    }


@router.get("/sensors")
def list_sensors():
    """All sensors as a GeoJSON FeatureCollection."""
    sql = """
        SELECT id, name, type, ST_AsGeoJSON(location) AS geometry
        FROM sensors
        ORDER BY id
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql)).mappings().all()

    return {
        "type": "FeatureCollection",
        "features": [
            _feature(r, {"name": r["name"], "type": r["type"]}) for r in rows
        ],
    }


# NOTE: declared before /sensors/{sensor_id}/history, though the paths can't clash anyway.
@router.get("/sensors/latest")
def latest_readings():
    """Every sensor with its most recent reading, as GeoJSON (for the map)."""
    # LEFT JOIN LATERAL = "for each sensor row, run this little subquery".
    # The subquery grabs that sensor's newest reading (it uses the (sensor_id, timestamp DESC) index).
    # LEFT JOIN keeps sensors that have no readings yet; their reading fields come back null.
    sql = """
        SELECT s.id, s.name, s.type, ST_AsGeoJSON(s.location) AS geometry,
               r.aqi, r.pm25, r.temperature, r.timestamp
        FROM sensors s
        LEFT JOIN LATERAL (
            SELECT aqi, pm25, temperature, timestamp
            FROM readings
            WHERE sensor_id = s.id
            ORDER BY timestamp DESC
            LIMIT 1
        ) r ON true
        ORDER BY s.id
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql)).mappings().all()

    return {
        "type": "FeatureCollection",
        "features": [
            _feature(
                r,
                {
                    "name": r["name"],
                    "type": r["type"],
                    "aqi": r["aqi"],
                    "pm25": r["pm25"],
                    "temperature": r["temperature"],
                    "timestamp": r["timestamp"],  # UTC, serialized as ISO 8601
                },
            )
            for r in rows
        ],
    }


@router.get("/sensors/{sensor_id}/history")
def sensor_history(sensor_id: int, hours: int = Query(24, ge=1, le=720)):
    """Readings from the last `hours` hours for one sensor, oldest first (ready for a chart)."""
    sql = """
        SELECT timestamp, aqi, pm25, temperature
        FROM readings
        WHERE sensor_id = :sensor_id
          AND timestamp >= now() - make_interval(hours => :hours)
        ORDER BY timestamp
    """
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM sensors WHERE id = :id"), {"id": sensor_id}
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail=f"sensor {sensor_id} not found")

        rows = conn.execute(text(sql), {"sensor_id": sensor_id, "hours": hours}).mappings().all()

    return [dict(r) for r in rows]


@router.post("/readings/bulk", status_code=201)
def create_readings_bulk(readings: ReadingsBulk):
    """Insert many readings at once (the simulator uses this)."""
    ids = sorted({r.sensor_id for r in readings})

    # engine.begin() = one transaction: it commits at the end, or rolls back if we raise.
    with engine.begin() as conn:
        # Check sensor ids ourselves so an unknown one gives a clean 404, not a database 500.
        known = {
            row[0]
            for row in conn.execute(
                text("SELECT id FROM sensors WHERE id = ANY(:ids)"), {"ids": ids}
            )
        }
        unknown = [i for i in ids if i not in known]
        if unknown:
            raise HTTPException(status_code=404, detail=f"unknown sensor_id(s): {unknown}")

        # COALESCE(x, now()): use the client's timestamp if given, otherwise the DB's current time.
        # CAST(... AS timestamptz) is how we say "this parameter is a timestamp" to Postgres.
        sql = """
            INSERT INTO readings (sensor_id, aqi, pm25, temperature, timestamp)
            VALUES (:sensor_id, :aqi, :pm25, :temperature,
                    COALESCE(CAST(:ts AS timestamptz), now()))
        """
        rows = [
            {
                "sensor_id": r.sensor_id,
                "aqi": r.aqi,
                "pm25": r.pm25,
                "temperature": r.temperature,
                # Whatever offset the client sent (e.g. +05:30), store it as UTC.
                "ts": r.timestamp.astimezone(timezone.utc) if r.timestamp else None,
            }
            for r in readings
        ]
        conn.execute(text(sql), rows)  # a list of dicts = one INSERT per dict (executemany)

    return {"inserted": len(rows)}