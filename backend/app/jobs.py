"""Background jobs: the 24-hour forecast, forecast alerts and anomaly alerts.

  python -m app.jobs          # runs every JOBS_INTERVAL_S seconds (default 300) until stopped
  python -m app.jobs --once   # one run, then exit (for demos and tests)

This file talks to the database. The decisions are made by pure functions in forecast.py, rules.py and alerting.py.
One run = one database transaction, so a run is saved completely or not at all.
"""
import argparse
import json
import logging
import math
import signal
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import config, real
from .alerting import (
    OpenAlert, Plan, anomaly_wants, forecast_want, plan_anomaly_alerts, plan_forecast_alerts,
)
from .db import engine
from .forecast import HISTORY_DAYS, METHOD, floor_hour, forecast_next_24h, hourly_profile
from .logs import fields, setup_logging
from .rules import Thresholds, find_anomalies

log = logging.getLogger("twin.jobs")

LATEST_MAX_AGE = timedelta(minutes=30)  # an older newest reading is not blended into the forecast


@dataclass
class SensorState:
    id: int
    name: str
    latest_aqi: float | None
    latest_time: datetime | None


@dataclass
class RunSummary:
    sensors: int = 0
    forecast_rows: int = 0
    skipped: list = field(default_factory=list)  # [{"sensor_id": 3, "reason": "..."}]
    alerts_created: int = 0
    alerts_updated: int = 0
    alerts_resolved: int = 0
    forecasts_deleted: int = 0  # old forecasts removed at the end of the run
    duration_ms: float = 0.0


def thresholds_from_config() -> Thresholds:
    return Thresholds(
        jump_aqi=config.ANOMALY_JUMP_AQI,
        # A run must see every jump that happened since the previous run, so the window is never shorter than the interval.
        jump_window_minutes=max(config.ANOMALY_JUMP_WINDOW_MINUTES, config.JOBS_INTERVAL_S / 60),
        stuck_minutes=config.ANOMALY_STUCK_MINUTES,
        stuck_min_readings=config.ANOMALY_STUCK_MIN_READINGS,
        silent_minutes=config.ANOMALY_SILENT_MINUTES,
        outlier_aqi=config.ANOMALY_OUTLIER_AQI,
        outlier_min_neighbours=config.ANOMALY_OUTLIER_MIN_NEIGHBOURS,
    )


# ---- reading from the database. Everything is limited to `timestamp <= now`, so a run is repeatable for any `now`. ----

def load_sensors(conn, now: datetime) -> list[SensorState]:
    """Every sensor with its newest reading (the same idea as /sensors/latest)."""
    sql = """
        SELECT s.id, s.name, r.aqi, r.timestamp
        FROM sensors s
        LEFT JOIN LATERAL (
            SELECT aqi, timestamp FROM readings
            WHERE sensor_id = s.id AND timestamp <= :now
            ORDER BY timestamp DESC LIMIT 1
        ) r ON true
        ORDER BY s.id
    """
    return [SensorState(*row) for row in conn.execute(text(sql), {"now": now})]


def load_hourly(conn, now: datetime) -> dict[int, list]:
    """The last 7 days, one average per sensor and calendar hour (the database does the averaging, not Python)."""
    end = floor_hour(now)
    sql = """
        SELECT sensor_id, date_trunc('hour', timestamp, 'UTC') AS hour, avg(aqi)::float8 AS aqi
        FROM readings
        WHERE timestamp >= :start AND timestamp < :end AND aqi IS NOT NULL
        GROUP BY 1, 2
    """
    result: dict[int, list] = {}
    for sensor_id, hour, aqi in conn.execute(text(sql), {"start": end - timedelta(days=HISTORY_DAYS), "end": end}):
        result.setdefault(sensor_id, []).append((hour, aqi))
    return result


def load_recent(conn, now: datetime, minutes: float) -> dict[int, list]:
    sql = """
        SELECT sensor_id, timestamp, aqi FROM readings
        WHERE timestamp >= :since AND timestamp <= :now AND aqi IS NOT NULL
        ORDER BY sensor_id, timestamp
    """
    result: dict[int, list] = {}
    for sensor_id, ts, aqi in conn.execute(text(sql), {"since": now - timedelta(minutes=minutes), "now": now}):
        result.setdefault(sensor_id, []).append((ts, aqi))
    return result


def load_neighbours(conn, radius_m: float) -> dict[int, list]:
    """{sensor_id: [ids of the sensors of the same type within radius_m metres]}. geography = distances in metres."""
    sql = """
        SELECT a.id, b.id FROM sensors a
        JOIN sensors b ON b.id <> a.id AND b.type = a.type
                      AND ST_DWithin(a.location::geography, b.location::geography, :radius)
        ORDER BY a.id, b.id
    """
    result: dict[int, list] = {}
    for sensor_id, other in conn.execute(text(sql), {"radius": radius_m}):
        result.setdefault(sensor_id, []).append(other)
    return result


def load_open_alerts(conn, alert_type: str) -> list[OpenAlert]:
    sql = """
        SELECT id, sensor_id, dedupe_key, details FROM alerts
        WHERE type = :type AND status IN ('active', 'acknowledged')
    """
    return [OpenAlert(*row) for row in conn.execute(text(sql), {"type": alert_type})]


# ---- a. forecasts ----

def build_forecasts(sensors: list[SensorState], hourly: dict, now: datetime):
    """Returns ({sensor_id: [ForecastPoint]}, [{"sensor_id": ..., "reason": ...}] for the sensors that were skipped)."""
    forecasts, skipped = {}, []
    for sensor in sensors:
        fresh = sensor.latest_time is not None and now - sensor.latest_time <= LATEST_MAX_AGE
        profile = hourly_profile(hourly.get(sensor.id, []), now)
        result = forecast_next_24h(profile, sensor.latest_aqi if fresh else None, now)
        if result.skipped_reason:
            skipped.append({"sensor_id": sensor.id, "reason": result.skipped_reason})
        else:
            forecasts[sensor.id] = result.points
    return forecasts, skipped


def write_forecasts(conn, forecasts: dict, made_at: datetime, method: str = METHOD) -> int:
    """One INSERT for the whole run. made_at is the same for every row of the run. A repeat is skipped silently."""
    rows = [(sid, p) for sid, points in forecasts.items() for p in points]
    if not rows:
        return 0
    sql = """
        INSERT INTO forecasts (sensor_id, made_at, target_time, aqi_pred, aqi_low, aqi_high, method)
        SELECT t.sensor_id, CAST(:made_at AS timestamptz), t.target_time, t.aqi_pred, t.aqi_low, t.aqi_high, CAST(:method AS text)
        FROM unnest(
            CAST(:sensor_ids AS int[]), CAST(:target_times AS timestamptz[]),
            CAST(:preds AS real[]), CAST(:lows AS real[]), CAST(:highs AS real[])
        ) AS t(sensor_id, target_time, aqi_pred, aqi_low, aqi_high)
        ON CONFLICT DO NOTHING
    """
    params = {
        "made_at": made_at, "method": method,
        "sensor_ids": [sid for sid, _ in rows],
        "target_times": [p.target_time for _, p in rows],
        "preds": [p.aqi_pred for _, p in rows],
        "lows": [p.aqi_low for _, p in rows],
        "highs": [p.aqi_high for _, p in rows],
    }
    return conn.execute(text(sql), params).rowcount


# ---- b + c. alerts: write a Plan to the database ----

# ON CONFLICT ... WHERE repeats the predicate of the partial unique index uq_alerts_open_dedupe. If another run created the
# same open alert a moment ago, this updates it instead of inserting a second one. (xmax = 0) is true only for a real insert.
INSERT_ALERT_SQL = text("""
    INSERT INTO alerts (sensor_id, type, severity, message, status, details, dedupe_key, created_at)
    VALUES (:sensor_id, :type, :severity, :message, 'active', CAST(:details AS jsonb), :dedupe_key, :now)
    ON CONFLICT (dedupe_key) WHERE status IN ('active', 'acknowledged')
    DO UPDATE SET message = EXCLUDED.message, details = EXCLUDED.details
    RETURNING (xmax = 0) AS inserted
""")
UPDATE_ALERT_SQL = text("""
    UPDATE alerts SET message = COALESCE(:message, message), details = CAST(:details AS jsonb)
    WHERE id = :id AND status IN ('active', 'acknowledged')
""")
RESOLVE_ALERT_SQL = text("""
    UPDATE alerts SET status = 'resolved', resolved_at = :now, details = CAST(:details AS jsonb)
    WHERE id = :id AND status IN ('active', 'acknowledged')
""")


def apply_plan(conn, plan: Plan, alert_type: str, now: datetime) -> tuple[int, int, int]:
    """Returns (created, updated, resolved)."""
    created = updated = resolved = 0
    for want in plan.create:
        inserted = conn.execute(INSERT_ALERT_SQL, {
            "sensor_id": want.sensor_id, "type": alert_type, "severity": want.severity, "message": want.message,
            "details": json.dumps(want.details), "dedupe_key": want.dedupe_key, "now": now,
        }).scalar_one()
        created, updated = (created + 1, updated) if inserted else (created, updated + 1)
    for change in plan.update:
        updated += conn.execute(UPDATE_ALERT_SQL, {
            "id": change.alert_id, "message": change.message, "details": json.dumps(change.details),
        }).rowcount
    for change in plan.resolve:
        resolved += conn.execute(RESOLVE_ALERT_SQL, {
            "id": change.alert_id, "now": now, "details": json.dumps(change.details),
        }).rowcount
    return created, updated, resolved


# ---- retention ----

def delete_old_forecasts(conn, now: datetime, retention_hours: float) -> int:
    """Deletes the forecasts made more than `retention_hours` ago, for all sensors, with ONE statement. Returns how many rows went.
    (It runs after this run's own forecasts were written, so a working job never deletes its newest set.)"""
    if not (math.isfinite(retention_hours) and retention_hours > 0):  # a wrong setting must never delete everything
        log.warning("forecast_retention_ignored", extra=fields(retention_hours=retention_hours))
        return 0
    cutoff = now - timedelta(hours=retention_hours)
    return conn.execute(text("DELETE FROM forecasts WHERE made_at < :cutoff"), {"cutoff": cutoff}).rowcount


# ---- one run ----

def run_once(db_engine=engine, now: datetime | None = None, thresholds: Thresholds | None = None) -> RunSummary:
    now = now or datetime.now(timezone.utc)
    t = thresholds or thresholds_from_config()
    started = time.perf_counter()
    summary = RunSummary()

    real_ids, model_points = real.update(db_engine, now)

    with db_engine.begin() as conn:
        sensors = load_sensors(conn, now)
        summary.sensors = len(sensors)

        # a. forecasts
        forecasts, summary.skipped = build_forecasts([s for s in sensors if s.id not in model_points], load_hourly(conn, now), now)
        summary.forecast_rows = write_forecasts(conn, forecasts, now)
        summary.forecast_rows += write_forecasts(conn, model_points, now, real.METHOD)
        forecasts.update(model_points)

        # b. forecast alerts
        names = {s.id: s.name for s in sensors}
        wants = {}
        for sensor_id, points in forecasts.items():
            if want := forecast_want(sensor_id, names[sensor_id], points, now):
                wants[sensor_id] = want
        forecast_plan = plan_forecast_alerts(wants, set(forecasts), load_open_alerts(conn, "forecast") , now)

        # c. anomaly rules
        recent = load_recent(conn, now, max(t.jump_window_minutes, t.stuck_minutes))
        findings = find_anomalies({s.id: s.latest_time for s in sensors if s.id not in real_ids}, recent, now, t,
                                  load_neighbours(conn, config.ANOMALY_OUTLIER_RADIUS_M))
        anomaly_plan = plan_anomaly_alerts(anomaly_wants(findings), load_open_alerts(conn, "anomaly"))

        for plan, alert_type in ((forecast_plan, "forecast"), (anomaly_plan, "anomaly")):
            created, updated, resolved = apply_plan(conn, plan, alert_type, now)
            summary.alerts_created += created
            summary.alerts_updated += updated
            summary.alerts_resolved += resolved

        # e. retention: the last step, in the same transaction
        summary.forecasts_deleted = delete_old_forecasts(conn, now, config.FORECAST_RETENTION_HOURS)

    summary.duration_ms = round((time.perf_counter() - started) * 1000, 1)
    # d. one structured line per run
    log.info("jobs_run", extra=fields(
        sensors=summary.sensors, forecast_rows=summary.forecast_rows, sensors_skipped=len(summary.skipped),
        skipped=summary.skipped, alerts_created=summary.alerts_created, alerts_updated=summary.alerts_updated,
        alerts_resolved=summary.alerts_resolved, forecasts_deleted=summary.forecasts_deleted, duration_ms=summary.duration_ms,
    ))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Forecast, forecast alerts and anomaly alerts")
    parser.add_argument("--once", action="store_true", help="run once and exit")
    args = parser.parse_args(argv)
    setup_logging()

    if args.once:
        run_once()
        return

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())  # finish the current run, then exit
    log.info("started", extra=fields(interval_s=config.JOBS_INTERVAL_S))
    while not stop.is_set():
        try:
            run_once()
        except Exception as e:  # the database may be down for a while: log it and try again at the next interval
            log.error("jobs_run_failed", extra=fields(error=f"{type(e).__name__}: {str(e).splitlines()[0]}"))
        stop.wait(config.JOBS_INTERVAL_S)  # sleeps, but wakes at once on Ctrl+C or docker stop
    log.info("stopped")


if __name__ == "__main__":
    main()