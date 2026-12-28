import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from features import FEATURES, make_rows, to_series

HERE = Path(__file__).parent
LOCATIONS = {"padmapukur": 5614, "jadavpur": 6950, "fort_william": 6981, "victoria": 10633,
             "bidhannagar": 10851, "rabindra_sarobar": 10904, "ballygunge": 10918}
MAX_AGE_HOURS = 6   # older data than this: no forecast
MIN_HOURS = 24      # needed out of the last 48


def api_key():
    if os.getenv("OPENAQ_API_KEY"):
        return os.getenv("OPENAQ_API_KEY")
    env = (HERE.parent / ".env").read_text(encoding="utf-8-sig")
    return next(l.split("=", 1)[1].strip() for l in env.splitlines() if l.startswith("OPENAQ_API_KEY="))


def get(path, **params):
    url = f"https://api.openaq.org/v3/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"X-API-Key": api_key()})
    for attempt in range(1, 4):
        time.sleep(1.2)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)["results"]
        except OSError:  # covers timeouts, resets and HTTP errors
            if attempt == 3:
                raise
            time.sleep(10 * attempt)


def recent(location_id, now):
    values = []
    for sensor in get(f"locations/{location_id}/sensors"):
        if sensor["parameter"]["name"] != "pm25":
            continue
        rows = get(f"sensors/{sensor['id']}/hours",
                   datetime_from=(now - timedelta(hours=72)).strftime("%Y-%m-%dT%H:00:00Z"),
                   datetime_to=now.strftime("%Y-%m-%dT%H:%M:%SZ"), limit=200)
        values += [{"time_utc": r["period"]["datetimeFrom"]["utc"], "pm25": r["value"]}
                   for r in rows if r["value"] is not None and 0 <= r["value"] <= 1000]
    return pd.DataFrame(values)


def aqi(pm25):
    """Indicative AQI from CPCB PM2.5 limits (the official one uses a 24-hour average)."""
    return int(round(np.interp(pm25, [0, 30, 60, 90, 120, 250, 380], [0, 50, 100, 200, 300, 400, 500])))


def forecast(series, station, model, meta):
    """24 forecast rows from the newest hour of the series."""
    rows = make_rows(series, station)
    rows = rows[rows.index == series.index[-1]].sort_values("horizon")
    out = model.predict(rows[FEATURES])
    if meta["mode"] == "change":
        out = out + rows["now"].to_numpy()
    result = []
    for t, p, low, high in zip(rows["target_time"], out, meta["low"], meta["high"]):
        p = max(float(p), 0.0)
        result.append({"target_time": t.isoformat(), "pm25": round(p, 1), "aqi": aqi(p),
                       "aqi_low": aqi(max(p + low, 0)), "aqi_high": aqi(max(p + high, 0))})
    return result


def main():
    model = lgb.Booster(model_file=str(HERE / "model.txt"))
    meta = json.loads((HERE / "model_meta.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    output = {}
    for number, name in enumerate(meta["stations"]):
        try:
            frame = recent(LOCATIONS[name], now)
        except OSError as error:
            print(f"{name:18} skipped: download failed ({error})")
            continue
        if frame.empty:
            print(f"{name:18} skipped: no recent data")
            continue
        series = to_series(frame).dropna()
        series = series.asfreq("h")
        age = (pd.Timestamp(now) - series.index[-1]).total_seconds() / 3600
        count = int(series.tail(48).count())
        if age > MAX_AGE_HOURS or count < MIN_HOURS:
            print(f"{name:18} skipped: {age:.0f} h old, {count} of 48 hours")
            continue
        output[name] = forecast(series, number, model, meta)
        values = [r["aqi"] for r in output[name]]
        print(f"{name:18} ok: {age:.0f} h old, next 24 h AQI {min(values)} to {max(values)}")
    (HERE / "forecast.json").write_text(json.dumps(output, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()