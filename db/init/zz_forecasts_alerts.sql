-- Forecast and alert tables. Safe to run more than once (no DROP, only IF NOT EXISTS).
-- The zz_ prefix makes Postgres run it after init.sql on a fresh volume.

CREATE TABLE IF NOT EXISTS forecasts (
    id          BIGSERIAL PRIMARY KEY,
    sensor_id   INT NOT NULL REFERENCES sensors(id) ON DELETE CASCADE,
    made_at     TIMESTAMPTZ NOT NULL,                -- when the forecast was produced (UTC)
    target_time TIMESTAMPTZ NOT NULL,                -- the hour being predicted (UTC)
    aqi_pred    REAL NOT NULL CHECK (aqi_pred >= 0 AND aqi_pred <= 1000),
    aqi_low     REAL,                                -- optional uncertainty band
    aqi_high    REAL,
    method      TEXT NOT NULL DEFAULT 'seasonal_baseline',
    UNIQUE (sensor_id, made_at, target_time)
);
CREATE INDEX IF NOT EXISTS idx_forecasts_sensor_target ON forecasts (sensor_id, target_time);
CREATE INDEX IF NOT EXISTS idx_forecasts_made_at       ON forecasts (made_at DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id              BIGSERIAL PRIMARY KEY,
    sensor_id       INT REFERENCES sensors(id) ON DELETE CASCADE,
    type            TEXT NOT NULL CHECK (type IN ('forecast', 'anomaly')),
    severity        TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'acknowledged', 'resolved')),
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    dedupe_key      TEXT NOT NULL,                   -- for example sensor id + date + band
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at TIMESTAMPTZ,
    resolved_at     TIMESTAMPTZ
);

-- Only one unresolved alert per dedupe_key, so the same problem never creates a second alert.
CREATE UNIQUE INDEX IF NOT EXISTS uq_alerts_open_dedupe
    ON alerts (dedupe_key) WHERE status IN ('active', 'acknowledged');
CREATE INDEX IF NOT EXISTS idx_alerts_status_created ON alerts (status, created_at DESC);

-- Who changed what. Rows are only added, never edited, by the API.
CREATE TABLE IF NOT EXISTS audit_log (
    id          BIGSERIAL PRIMARY KEY,
    at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_email TEXT,
    actor_role  TEXT NOT NULL,
    action      TEXT NOT NULL,                       -- for example alert.acknowledge
    target      TEXT NOT NULL,                       -- for example alert 12
    details     JSONB NOT NULL DEFAULT '{}'::jsonb
);
