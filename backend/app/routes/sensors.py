import json
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError

from ..audit import record
from ..auth import require_upload
from ..db import engine
from ..readings_repo import insert_readings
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


@router.get("/city/trend")
def city_trend(hours: int = Query(24, ge=1, le=168)):
    """Average AQI of the simulated sensors in 30-minute buckets, oldest first (for the city trend chart)."""
    sql = """
        SELECT date_bin(interval '30 minutes', r.timestamp, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS timestamp,
               round(avg(r.aqi)::numeric, 1)::float AS aqi
        FROM readings r
        JOIN sensors s ON s.id = r.sensor_id
        WHERE s.type <> 'air_quality_real' AND r.aqi IS NOT NULL
          AND r.timestamp >= now() - make_interval(hours => :hours)
          AND r.timestamp <= now()
        GROUP BY 1
        ORDER BY 1
    """
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), {"hours": hours}).mappings()]


@router.get("/sensors/{sensor_id}/history")
def sensor_history(
    sensor_id: int,
    hours: int = Query(24, ge=1, le=720),
    bucket_minutes: int = Query(5, ge=1, le=1440),
):
    """Last `hours` of readings for one sensor, averaged into `bucket_minutes` buckets, oldest first.

    Why buckets: the simulator posts every 5 s (17,280 rows per sensor per day). Sending all of
    them would be megabytes of JSON and thousands of chart points. 24 h in 5-min buckets = 288 points.
    """
    # date_bin(width, value, origin) snaps each timestamp down to the start of its bucket, counting
    # from a fixed origin, so buckets line up the same way on every request. GROUP BY then averages
    # each bucket. (The output column keeps the name `timestamp` so the frontend doesn't change.)
    sql = """
        SELECT date_bin(make_interval(mins => :bucket), timestamp,
                        TIMESTAMPTZ '2000-01-01 00:00:00+00') AS timestamp,
               round(avg(aqi)::numeric, 1)::float          AS aqi,
               round(avg(pm25)::numeric, 1)::float         AS pm25,
               round(avg(temperature)::numeric, 1)::float  AS temperature
        FROM readings
        WHERE sensor_id = :sensor_id
          AND timestamp >= now() - make_interval(hours => :hours)
        GROUP BY 1
        ORDER BY 1
    """
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM sensors WHERE id = :id"), {"id": sensor_id}
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail=f"sensor {sensor_id} not found")

        rows = conn.execute(
            text(sql), {"sensor_id": sensor_id, "hours": hours, "bucket": bucket_minutes}
        ).mappings().all()

    return [dict(r) for r in rows]


@router.post("/readings/bulk", status_code=201)
def create_readings_bulk(readings: ReadingsBulk, user: dict | None = Depends(require_upload)):
    """Insert many readings at once. A reading that is already stored is skipped, not an error."""
    ids = sorted({r.sensor_id for r in readings})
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

        try:
            inserted = insert_readings(conn, rows)  # shared with the Kafka consumer
        except IntegrityError:
            # The database refused the data: a sensor was deleted after our check above,
            # or a CHECK constraint failed. Nothing is saved (the transaction rolls back).
            raise HTTPException(status_code=409, detail="database rejected the readings; nothing was saved")
        except DataError:
            # ReadingIn already rejects every value we know the columns cannot hold. This is the safety net:
            # a value that still slips through is the client's problem (422), not a server crash (500).
            raise HTTPException(status_code=422, detail="a value is outside what the database can store; nothing was saved")

        if user:
            record(conn, user, "readings.upload", f"{len(ids)} sensor(s)", {"inserted": inserted})

    return {"inserted": inserted, "duplicates_ignored": len(rows) - inserted}