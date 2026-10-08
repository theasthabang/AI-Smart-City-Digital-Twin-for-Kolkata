"""Sensor simulator for the Kolkata digital twin.

  python generate_data.py --plot [--sensor-id 3]   # draw one simulated day (no API needed)
  python generate_data.py --backfill 48            # post 48 h of history, then exit
  python generate_data.py                          # live mode: post a reading per sensor every 5 s
"""
import argparse
import itertools
import math
import random
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

# India has no daylight saving, so a fixed +05:30 offset is exactly Kolkata local time.
IST = timezone(timedelta(hours=5, minutes=30))

# ---- Tunable knobs ---------------------------------------------------------
BATCH_SIZE = 500             # readings per POST when backfilling
BACKFILL_STEP_MINUTES = 10   # one reading per sensor every 10 min in backfilled history
LIVE_INTERVAL_SECONDS = 5

DRIFT_STD = 0.08             # slow wandering: about +/-8% of the baseline
DRIFT_TAU_H = 3.0            # ...and it forgets old wandering over ~3 hours
SPIKE_RATE_PER_H = 1 / 12    # about 2 pollution spikes per sensor per day
SPIKE_TAU_H = 0.75           # a spike fades to ~37% after 45 minutes


def gauss_bump(hour: float, centre: float, width: float) -> float:
    """A smooth hill that is 1.0 at `centre` and fades out over about `width` hours."""
    return math.exp(-((hour - centre) ** 2) / (2 * width**2))


def daily_factor(hour: float) -> float:
    """Multiplier on the baseline AQI by IST hour of day (0-24)."""
    return (
        0.75                                  # night level: the cleanest time
        + 0.10 * gauss_bump(hour, 14.0, 4.0)  # slightly higher through the day
        + 0.35 * gauss_bump(hour, 9.0, 1.5)   # morning rush hour
        + 0.50 * gauss_bump(hour, 19.0, 1.8)  # evening rush hour (a bit worse)
    )


class SensorModel:
    """Generates plausible readings for one sensor. Call step(ts) with increasing times."""

    def __init__(self, sensor_id: int):
        # Seeded by the sensor id -> the same sensor always gets the same baseline.
        stable = random.Random(sensor_id * 7919)
        self.sensor_id = sensor_id
        self.baseline = stable.uniform(60, 170)
        self.temp_offset = stable.uniform(-1.0, 1.0)

        # Unseeded -> the noise is different on every run.
        self.rng = random.Random()
        self.drift = 0.0   # slowly wandering value (fraction of baseline)
        self.spike = 0.0   # current extra pollution from spikes (AQI points)
        self.last_ts = None

    def step(self, ts: datetime) -> dict:
        # How much time passed since the previous reading, in hours.
        dt = 0.0 if self.last_ts is None else (ts - self.last_ts).total_seconds() / 3600
        self.last_ts = ts

        # Drift: a mean-reverting random walk (Ornstein-Uhlenbeck). It is pulled back toward 0
        # and kicked by small random pushes, so it wanders slowly instead of jumping around.
        sigma = DRIFT_STD * math.sqrt(2 / DRIFT_TAU_H)
        self.drift += -self.drift / DRIFT_TAU_H * dt + sigma * math.sqrt(dt) * self.rng.gauss(0, 1)

        # Spikes: decay exponentially; new ones arrive at random (Poisson-style).
        self.spike *= math.exp(-dt / SPIKE_TAU_H)
        if self.rng.random() < 1 - math.exp(-SPIKE_RATE_PER_H * dt):
            self.spike += self.baseline * self.rng.uniform(0.6, 1.6)

        local = ts.astimezone(IST)
        hour = local.hour + local.minute / 60 + local.second / 3600

        aqi = (
            self.baseline * daily_factor(hour) * (1 + self.drift)
            + self.spike
            + self.rng.gauss(0, 0.015 * self.baseline)  # small measurement noise
        )
        aqi = min(max(aqi, 10), 1000)  # keep inside what the API accepts (0-1000)

        # Rough, simplified relations: PM2.5 follows AQI; temperature is a daily sine wave
        # (hottest ~14:30, coolest ~02:30) around 28 C.
        pm25 = max(0.0, aqi * 0.45 + self.rng.gauss(0, 3))
        temperature = (
            28 + 4.5 * math.cos(2 * math.pi * (hour - 14.5) / 24)
            + self.temp_offset + self.rng.gauss(0, 0.2)
        )

        return {
            "sensor_id": self.sensor_id,
            "aqi": round(aqi, 1),
            "pm25": round(pm25, 1),
            "temperature": round(temperature, 1),
        }


# ---- Modes -----------------------------------------------------------------

def plot_day(sensor_id: int):
    import matplotlib.pyplot as plt  # imported here so live/backfill don't need matplotlib

    model = SensorModel(sensor_id)
    midnight = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    times = [midnight + timedelta(minutes=5 * i) for i in range(24 * 12 + 1)]
    rows = [model.step(t) for t in times]
    hours = [i * 5 / 60 for i in range(len(times))]

    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(10, 7))
    for ax, key, label in zip(axes, ("aqi", "pm25", "temperature"), ("AQI", "PM2.5 (µg/m³)", "Temp (°C)")):
        ax.plot(hours, [r[key] for r in rows])
        ax.set_ylabel(label)
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("Hour of day (IST)")
    axes[-1].set_xticks(range(0, 25, 3))
    axes[0].set_title(f"Sensor {sensor_id}: one simulated day")
    plt.tight_layout()
    plt.show()


def get_sensor_ids(api_url: str) -> list[int]:
    """Ask the API which sensors exist (GET /sensors returns GeoJSON features with ids)."""
    r = requests.get(f"{api_url}/sensors", timeout=10)
    r.raise_for_status()
    return [f["id"] for f in r.json()["features"]]


def post_bulk(api_url: str, readings: list[dict]):
    r = requests.post(f"{api_url}/readings/bulk", json=readings, timeout=60)
    r.raise_for_status()


def backfill(api_url: str, sensor_ids: list[int], hours: int):
    models = [SensorModel(i) for i in sensor_ids]
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    step = timedelta(minutes=BACKFILL_STEP_MINUTES)
    n_steps = int(timedelta(hours=hours) / step)

    def all_readings():
        # Walk forward in time; every sensor gets a reading at each step.
        for k in range(n_steps + 1):
            ts = now - timedelta(hours=hours) + k * step
            for m in models:
                yield {**m.step(ts), "timestamp": ts.isoformat()}  # explicit UTC timestamp

    total = 0
    stream = all_readings()
    while batch := list(itertools.islice(stream, BATCH_SIZE)):
        post_bulk(api_url, batch)
        total += len(batch)
        print(f"posted {total} readings", end="\r", flush=True)
    print(f"\nDone: {total} readings for {len(models)} sensors over the last {hours} h.")


def live(api_url: str, sensor_ids: list[int]):
    models = [SensorModel(i) for i in sensor_ids]
    print(f"Live mode: {len(models)} sensors, one reading each every {LIVE_INTERVAL_SECONDS}s. Ctrl+C to stop.")
    while True:
        now = datetime.now(timezone.utc)
        # No "timestamp" field: the API stamps each reading with the DB's now() (UTC).
        readings = [m.step(now) for m in models]
        try:
            post_bulk(api_url, readings)
            print(f"{now.astimezone(IST):%H:%M:%S} IST  posted {len(readings)} readings")
        except requests.RequestException as e:
            print(f"post failed ({e}); will retry")
        time.sleep(LIVE_INTERVAL_SECONDS)


def main():
    p = argparse.ArgumentParser(description="Kolkata sensor data simulator")
    p.add_argument("--plot", action="store_true", help="plot one simulated day for one sensor")
    p.add_argument("--sensor-id", type=int, default=1, help="sensor to plot (default 1)")
    p.add_argument("--backfill", type=int, metavar="HOURS", help="post HOURS of history, then exit")
    p.add_argument("--api-url", default="http://localhost:8000", help="backend base URL")
    args = p.parse_args()

    if args.plot:
        plot_day(args.sensor_id)
        return
    if args.backfill is not None and args.backfill < 1:
        p.error("--backfill HOURS must be at least 1")

    try:
        ids = get_sensor_ids(args.api_url)
    except requests.RequestException as e:
        sys.exit(f"Can't reach the API at {args.api_url}: {e}\nIs uvicorn running?")
    if not ids:
        sys.exit("The API has no sensors. Did db/init.sql run?")

    try:
        if args.backfill:
            backfill(args.api_url, ids, args.backfill)
        else:
            live(args.api_url, ids)
    except KeyboardInterrupt:
        print("\nStopped.")
    except requests.RequestException as e:
        sys.exit(f"\nAPI error: {e}")


if __name__ == "__main__":
    main()