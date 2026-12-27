"""The ONE place that inserts readings. The HTTP API and the Kafka consumer both use it."""
from sqlalchemy import text

# unnest() turns five parallel arrays into five columns, one row per position, so ONE statement
# inserts the whole batch (instead of one INSERT per row).
# ON CONFLICT (sensor_id, timestamp) DO NOTHING: a reading we already have is skipped silently
# (it hits the UNIQUE index readings_sensor_time_idx on (sensor_id, timestamp)), so repeats are harmless.
# CAST(... AS type[]) tells Postgres what the Python lists contain. We write CAST() rather than
# ":name::type" because SQLAlchemy would misread the "::" after a parameter.
INSERT_READINGS_SQL = text("""
    INSERT INTO readings (sensor_id, aqi, pm25, temperature, timestamp)
    SELECT t.sensor_id, t.aqi, t.pm25, t.temperature, COALESCE(t.ts, now())
    FROM unnest(
        CAST(:sensor_ids   AS int[]),
        CAST(:aqis         AS real[]),
        CAST(:pm25s        AS real[]),
        CAST(:temperatures AS real[]),
        CAST(:tss          AS timestamptz[])
    ) AS t(sensor_id, aqi, pm25, temperature, ts)
    ON CONFLICT (sensor_id, timestamp) DO NOTHING
""")


def insert_readings(conn, rows: list[dict]) -> int:
    """Insert rows (dicts with sensor_id, aqi, pm25, temperature, ts) inside the caller's transaction.

    Returns how many rows were NEW. Rows that already existed are skipped and not counted.
    `ts` must be timezone-aware (we store UTC) or None, in which case the database uses now().
    Raises sqlalchemy IntegrityError if the database refuses a row (unknown sensor, CHECK failure).
    """
    params = {
        "sensor_ids": [r["sensor_id"] for r in rows],
        "aqis": [r["aqi"] for r in rows],
        "pm25s": [r["pm25"] for r in rows],
        "temperatures": [r["temperature"] for r in rows],
        "tss": [r["ts"] for r in rows],
    }
    return conn.execute(INSERT_READINGS_SQL, params).rowcount