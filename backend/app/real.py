"""Real OpenAQ stations: store their readings and forecast them with the trained model (ml/)."""
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import weather
from .forecast import ForecastPoint
from .logs import fields

log = logging.getLogger("twin.real")
ML_DIR = os.getenv("ML_DIR", "/app/ml")
TYPE = "air_quality_real"
METHOD = "lightgbm"


def real_ids(db_engine) -> set:
    with db_engine.begin() as conn:
        return {r[0] for r in conn.execute(text("SELECT id FROM sensors WHERE type = :t"), {"t": TYPE})}


def _sensor_id(db_engine, predict, station: str) -> int:
    name = station.replace("_", " ").title() + " (real)"
    with db_engine.begin() as conn:
        found = conn.execute(text("SELECT id FROM sensors WHERE name = :n AND type = :t"),
                             {"n": name, "t": TYPE}).scalar()
    if found:
        return found
    place = predict.get(f"locations/{predict.LOCATIONS[station]}")[0]["coordinates"]
    with db_engine.begin() as conn:
        return conn.execute(text(
            "INSERT INTO sensors (name, type, location) "
            "VALUES (:n, :t, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)) RETURNING id"),
            {"n": name, "t": TYPE, "lng": place["longitude"], "lat": place["latitude"]}).scalar_one()


def _temperatures(db_engine, sensor_id) -> dict:
    """{hour: degrees C} at the station. Empty if Open-Meteo cannot be reached."""
    with db_engine.begin() as conn:
        lat, lng = conn.execute(text("SELECT ST_Y(location::geometry), ST_X(location::geometry) "
                                     "FROM sensors WHERE id = :i"), {"i": sensor_id}).one()
    try:
        return weather.hourly_temperature(lat, lng)
    except Exception as e:  # temperature is extra: air quality must still be stored
        log.warning("temperature_failed", extra=fields(sensor_id=sensor_id, error=f"{type(e).__name__}: {e}"))
        return {}


def _update_station(db_engine, predict, station, number, model, meta, now):
    """Returns (sensor_id, forecast points). The network calls happen outside any transaction."""
    sensor_id = _sensor_id(db_engine, predict, station)
    frame = predict.recent(predict.LOCATIONS[station], now)
    if frame.empty:
        return sensor_id, []
    series = predict.to_series(frame).dropna().asfreq("h")
    temps = _temperatures(db_engine, sensor_id)
    rows = [{"s": sensor_id, "a": predict.aqi(v), "p": float(v), "t": t.to_pydatetime(),
             "temp": temps.get(t.to_pydatetime().replace(minute=0, second=0, microsecond=0))}
            for t, v in series.dropna().items()]
    with db_engine.begin() as conn:
        # a reading stored earlier without a temperature gets it now
        conn.execute(text("INSERT INTO readings (sensor_id, aqi, pm25, temperature, timestamp) "
                          "VALUES (:s, :a, :p, :temp, :t) "
                          "ON CONFLICT (sensor_id, timestamp) DO UPDATE SET temperature = EXCLUDED.temperature "
                          "WHERE readings.temperature IS NULL AND EXCLUDED.temperature IS NOT NULL"), rows)
    age = (now - series.index[-1].to_pydatetime()).total_seconds() / 3600
    if age > predict.MAX_AGE_HOURS or series.tail(48).count() < predict.MIN_HOURS:
        return sensor_id, []  # too old or too patchy: the baseline is used instead
    points = []
    for row in predict.forecast(series, number, model, meta):
        target = datetime.fromisoformat(row["target_time"])
        if target > now:
            points.append(ForecastPoint(target, row["aqi"], row["aqi_low"], row["aqi_high"]))
    return sensor_id, points


def update(db_engine, now):
    """Returns (ids of all real sensors, {sensor_id: model forecast}). Never stops the job."""
    forecasts = {}
    if os.getenv("OPENAQ_API_KEY"):
        try:
            import json
            sys.path.insert(0, ML_DIR) if ML_DIR not in sys.path else None
            import lightgbm as lgb
            import predict

            model = lgb.Booster(model_file=os.path.join(ML_DIR, "model.txt"))
            with open(os.path.join(ML_DIR, "model_meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
            for number, station in enumerate(meta["stations"]):
                try:
                    sensor_id, points = _update_station(db_engine, predict, station, number, model, meta, now)
                    if points:
                        forecasts[sensor_id] = points
                except Exception as e:  # one bad station must not stop the others
                    log.warning("station_failed", extra=fields(station=station, error=f"{type(e).__name__}: {e}"))
        except Exception as e:
            log.error("model_unavailable", extra=fields(error=f"{type(e).__name__}: {e}"))
    ids = real_ids(db_engine)
    log.info("real_update", extra=fields(real_sensors=len(ids), model_forecasts=len(forecasts)))
    return ids, forecasts
