-- Runs automatically the FIRST time the DB container starts (empty volume).
-- Re-runnable: it DROPS and recreates both tables, so running it wipes their data.

CREATE EXTENSION IF NOT EXISTS postgis;

DROP TABLE IF EXISTS readings;
DROP TABLE IF EXISTS sensors;

CREATE TABLE sensors (
    id       SERIAL PRIMARY KEY,
    name     TEXT NOT NULL,
    type     TEXT NOT NULL DEFAULT 'air_quality',
    -- SRID 4326 = WGS84 GPS coordinates. Point(x, y) means Point(LNG, LAT).
    location geometry(Point, 4326) NOT NULL,
    -- Guard against swapped lat/lng. A swapped Kolkata sensor would be lng 22.5 / lat 88.4:
    -- a perfectly valid point on Earth (near the Arctic), so PostGIS alone would accept it.
    CONSTRAINT sensors_in_kolkata CHECK (
        ST_X(location) BETWEEN 88.0 AND 88.8 AND ST_Y(location) BETWEEN 22.2 AND 23.0
    )
);

-- GiST = spatial index; speeds up "near this point / inside this area" queries.
CREATE INDEX sensors_location_idx ON sensors USING GIST (location);

CREATE TABLE readings (
    id          BIGSERIAL PRIMARY KEY,
    sensor_id   INT NOT NULL REFERENCES sensors(id) ON DELETE CASCADE,
    -- CHECKs repeat the API's rules, so bad data is refused no matter who writes it (API, Kafka
    -- consumer, manual SQL). In Postgres NaN sorts above every number, so BETWEEN rejects NaN and Infinity too.
    aqi         REAL CHECK (aqi BETWEEN 0 AND 1000),
    pm25        REAL CHECK (pm25 BETWEEN 0 AND 1000),
    temperature REAL CHECK (temperature BETWEEN -50 AND 70),
    -- TIMESTAMPTZ = an absolute instant (stored as UTC). The server also runs in UTC.
    timestamp   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Serves "latest readings for sensor X" without scanning the whole table.
-- UNIQUE: one reading per sensor per instant. Kafka can deliver a message twice (e.g. the consumer
-- crashes after the DB write but before committing its offset); the consumer's
-- INSERT ... ON CONFLICT DO NOTHING then silently ignores the repeat instead of storing a duplicate.
CREATE UNIQUE INDEX readings_sensor_time_idx ON readings (sensor_id, timestamp DESC);

-- ---------------------------------------------------------------------------
-- Seed: 20 Kolkata sensors. ST_MakePoint takes (LNG, LAT), longitude first!
-- Kolkata is roughly lng 88.4, lat 22.6. Swapped values would land far away.
-- ---------------------------------------------------------------------------
INSERT INTO sensors (name, location)
SELECT name, ST_SetSRID(ST_MakePoint(lng, lat), 4326)
FROM (VALUES
  ('Salt Lake Sector V',  88.4310, 22.5710),
  ('Park Street',         88.3520, 22.5535),
  ('Howrah Station',      88.3428, 22.5839),
  ('Garia',               88.3840, 22.4640),
  ('Dum Dum',             88.3930, 22.6220),
  ('Ballygunge',          88.3650, 22.5270),
  ('Esplanade',           88.3517, 22.5645),
  ('Behala',              88.3200, 22.4980),
  ('Jadavpur',            88.3710, 22.4990),
  ('New Town',            88.4790, 22.5800),
  ('Sealdah',             88.3700, 22.5670),
  ('Tollygunge',          88.3470, 22.4980),
  ('Shyambazar',          88.3730, 22.6010),
  ('Baranagar',           88.3650, 22.6400),
  ('Kasba',               88.3850, 22.5150),
  ('Victoria Memorial',   88.3426, 22.5448),
  ('Rajarhat',            88.4400, 22.6200),
  ('Ultadanga',           88.3990, 22.5940),
  ('Ruby Crossing',       88.4020, 22.5150),
  ('Kidderpore',          88.3180, 22.5390)
) AS v(name, lng, lat);

-- Sample readings (made-up numbers): an older and a latest reading per sensor,
-- so the "latest per sensor" query has something to pick between.
-- pm25 and temperature are rough fakes derived from the AQI.
INSERT INTO readings (sensor_id, aqi, pm25, temperature, timestamp)
SELECT s.id,
       v.aqi + o.delta,
       round((v.aqi + o.delta) * 0.45),
       28 + (s.id % 5),
       now() - o.age
FROM sensors s
JOIN (VALUES
    ('Salt Lake Sector V',  112),
    ('Park Street',         185),
    ('Howrah Station',      304),
    ('Garia',               96),
    ('Dum Dum',             214),
    ('Ballygunge',          142),
    ('Esplanade',           231),
    ('Behala',              78),
    ('Jadavpur',            64),
    ('New Town',            47),
    ('Sealdah',             281),
    ('Tollygunge',          118),
    ('Shyambazar',          203),
    ('Baranagar',           312),
    ('Kasba',               88),
    ('Victoria Memorial',   156),
    ('Rajarhat',            41),
    ('Ultadanga',           176),
    ('Ruby Crossing',       133),
    ('Kidderpore',          244)
) AS v(name, aqi) ON v.name = s.name
CROSS JOIN (VALUES (0, interval '0'), (-12, interval '1 hour')) AS o(delta, age);