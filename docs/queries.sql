-- PostGIS practice queries. Run them in DBeaver or psql.
-- ::geography makes distances come out in METRES (plain geometry 4326 gives degrees).

-- (a) Sensors within 3 km of Park Street.
-- ST_DWithin(a, b, metres) is a fast "is it within this distance?" test.
-- (The geography cast skips the geometry GIST index; irrelevant at 20 rows.)
SELECT s.id, s.name,
       round(ST_Distance(s.location::geography, p.location::geography)::numeric) AS distance_m
FROM sensors s
JOIN sensors p ON p.name = 'Park Street'      -- grab Park Street's location from the table
WHERE s.id <> p.id                            -- leave Park Street itself out
  AND ST_DWithin(s.location::geography, p.location::geography, 3000)
ORDER BY distance_m;

-- (b) The 5 sensors nearest to Howrah Station, with distance in metres.
-- Compute the distance, sort by it, keep the first 5.
-- (On huge tables you'd use ORDER BY location <-> point, which can use the GIST index.)
SELECT s.name,
       round(ST_Distance(s.location::geography, h.location::geography)::numeric) AS distance_m
FROM sensors s
JOIN sensors h ON h.name = 'Howrah Station'
WHERE s.id <> h.id
ORDER BY distance_m
LIMIT 5;

-- (c) Latest reading per sensor.
-- DISTINCT ON (sensor_id) keeps only the FIRST row per sensor_id, so the ORDER BY
-- (newest first within each sensor) decides which row that is. It must start with sensor_id.
SELECT DISTINCT ON (r.sensor_id)
       r.sensor_id, s.name, r.aqi, r.pm25, r.temperature, r.timestamp
FROM readings r
JOIN sensors s ON s.id = r.sensor_id
ORDER BY r.sensor_id, r.timestamp DESC;