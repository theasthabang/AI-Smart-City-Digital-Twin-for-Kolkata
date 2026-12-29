"""Sensor simulator for the Kolkata digital twin.

  python generate_data.py                           # live: one reading per sensor every 5 s -> Kafka
  python generate_data.py --interval 2              # live, every 2 s
  python generate_data.py --sink http               # live, but through POST /readings/bulk (no Kafka)
  python generate_data.py --backfill 48             # 48 h of history, then exit
  python generate_data.py --backfill 48 --sink http # the same without Kafka (only the API is needed)
  python generate_data.py --plot [--sensor-id 3]    # draw one simulated day (needs no API and no Kafka)

--sink kafka (default): simulator -> Kafka -> consumer -> database, and Kafka -> WebSocket -> browser.
--sink http:            simulator -> API -> database. The WebSocket sees nothing, because it listens to Kafka.

Every reading is one JSON object: sensor_id, aqi, pm25, temperature and a UTC ISO timestamp.
The Kafka message key is the sensor id, so one sensor's readings stay in order.
"""
import argparse
import itertools
import json
import math
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

# India has no daylight saving, so a fixed +05:30 offset is exactly Kolkata local time.
IST = timezone(timedelta(hours=5, minutes=30))

# ---- Tunable knobs ---------------------------------------------------------
BATCH_SIZE = 500             # readings per send when backfilling (the API accepts at most 1000 per POST)
BACKFILL_STEP_MINUTES = 10   # one reading per sensor every 10 min in backfilled history, on a fixed UTC grid
LIVE_INTERVAL_SECONDS = 5
DEFAULT_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
DEFAULT_TOPIC = os.getenv("KAFKA_TOPIC", "sensor.readings")  # same default as the backend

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


# ---- Plot and API helpers --------------------------------------------------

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
    return [f["id"] for f in r.json()["features"] if f["properties"].get("type") != "air_quality_real"]


# ---- Sinks: where the readings go. Both have send(readings) -> number of readings that FAILED ----

class HttpSink:
    """POST /readings/bulk. The API ignores a reading it already has, so repeats are harmless."""

    def __init__(self, api_url: str):
        self.api_url = api_url

    def describe(self) -> str:
        return f"{self.api_url}/readings/bulk"

    def send(self, readings: list[dict]) -> int:
        failed = 0
        for i in range(0, len(readings), BATCH_SIZE):
            chunk = readings[i:i + BATCH_SIZE]
            try:
                key = os.getenv("INGEST_KEY")  # the API refuses uploads without it
                r = requests.post(f"{self.api_url}/readings/bulk", json=chunk, timeout=60,
                                  headers={"X-Ingest-Key": key} if key else {})
                r.raise_for_status()
            except requests.RequestException as e:
                failed += len(chunk)
                print(f"POST failed: {e}")
        return failed

    def close(self):
        pass


class KafkaSink:
    """Publishes to the Kafka topic. Key = sensor id, value = the reading as JSON."""

    def __init__(self, bootstrap: str, topic: str):
        from confluent_kafka import Producer  # imported here so --plot and --sink http don't need it

        self.bootstrap, self.topic = bootstrap, topic
        self.producer = Producer({"bootstrap.servers": bootstrap, "acks": "all", "message.timeout.ms": 10_000})
        self.failed = 0

    def describe(self) -> str:
        return f"Kafka {self.bootstrap}, topic {self.topic}"

    def _on_delivery(self, err, _msg):
        if err is not None:
            self.failed += 1

    def send(self, readings: list[dict]) -> int:
        self.failed = 0
        for r in readings:
            try:
                self.producer.produce(
                    self.topic, key=str(r["sensor_id"]), value=json.dumps(r).encode(), on_delivery=self._on_delivery
                )
            except BufferError:  # the local queue is full (Kafka is slow or down)
                self.failed += 1
        self.producer.flush(10)  # wait for the broker's answer for every message
        return self.failed

    def close(self):
        self.producer.flush(5)


def make_sink(args):
    if args.sink == "http":
        return HttpSink(args.api_url)
    try:
        return KafkaSink(args.bootstrap, args.topic)
    except ImportError as e:
        sys.exit(f"Can't load confluent-kafka ({e}).\nRun the simulator in Docker, or use --sink http.")


# ---- Modes -----------------------------------------------------------------

def backfill(sensor_ids: list[int], sink, hours: int):
    models = [SensorModel(i) for i in sensor_ids]
    # Snap the end to a fixed 10-minute grid in UTC (..., 10:00, 10:10, 10:20, ...). A second run then makes the SAME
    # timestamps wherever it overlaps the first, and the database skips them, instead of storing readings a few seconds apart.
    step_s = BACKFILL_STEP_MINUTES * 60
    end = datetime.fromtimestamp(int(time.time()) // step_s * step_s, tz=timezone.utc)
    step = timedelta(seconds=step_s)
    n_steps = hours * 60 // BACKFILL_STEP_MINUTES
    start = end - n_steps * step

    def all_readings():
        # Walk forward in time; every sensor gets a reading at each step.
        for k in range(n_steps + 1):
            ts = start + k * step
            for m in models:
                yield {**m.step(ts), "timestamp": ts.isoformat()}  # UTC ISO timestamp

    total = failed = 0
    stream = all_readings()
    while batch := list(itertools.islice(stream, BATCH_SIZE)):
        failed += sink.send(batch)
        total += len(batch)
        print(f"sent {total} readings", end="\r", flush=True)
    sink.close()
    print(f"\nDone: {total} readings for {len(models)} sensors, {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} UTC.")
    if failed:
        sys.exit(f"{failed} readings failed to send.")


def live(sensor_ids: list[int], sink, interval: float):
    models = [SensorModel(i) for i in sensor_ids]
    print(f"Live mode: {len(models)} sensors, one reading each every {interval:g} s -> {sink.describe()}. Ctrl+C to stop.")
    while True:
        started = time.monotonic()
        now = datetime.now(timezone.utc)
        readings = [{**m.step(now), "timestamp": now.isoformat()} for m in models]  # UTC ISO timestamp
        failed = sink.send(readings)
        print(f"{now.astimezone(IST):%H:%M:%S} IST  sent {len(readings) - failed} readings" + (f", {failed} FAILED" if failed else ""))
        time.sleep(max(0.0, interval - (time.monotonic() - started)))  # keep the rhythm even when a send was slow


def main():
    p = argparse.ArgumentParser(description="Kolkata sensor data simulator")
    p.add_argument("--plot", action="store_true", help="plot one simulated day for one sensor")
    p.add_argument("--sensor-id", type=int, default=1, help="sensor to plot (default 1)")
    p.add_argument("--backfill", type=int, metavar="HOURS", help="send HOURS of history, then exit")
    p.add_argument("--sink", choices=["kafka", "http"], default="kafka", help="where readings go (default kafka)")
    p.add_argument("--bootstrap", default=DEFAULT_BOOTSTRAP, metavar="HOST:PORT", help="Kafka address (default localhost:9092)")
    p.add_argument("--topic", default=DEFAULT_TOPIC, help="Kafka topic (default sensor.readings)")
    p.add_argument("--api-url", default="http://localhost:8000", help="backend base URL (sensor ids come from here)")
    p.add_argument("--interval", type=float, default=LIVE_INTERVAL_SECONDS, help="seconds between live readings (default 5)")
    args = p.parse_args()

    if args.plot:
        plot_day(args.sensor_id)
        return
    if args.backfill is not None and args.backfill < 1:
        p.error("--backfill HOURS must be at least 1")
    if args.interval <= 0:
        p.error("--interval must be more than 0")

    try:
        ids = get_sensor_ids(args.api_url)
    except requests.RequestException as e:
        sys.exit(f"Can't reach the API at {args.api_url}: {e}\nIs the api container (or uvicorn) running?")
    if not ids:
        sys.exit("The API has no sensors. Did db/init/init.sql run?")

    sink = make_sink(args)
    try:
        if args.backfill:
            backfill(ids, sink, args.backfill)
        else:
            live(ids, sink, args.interval)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        sink.close()


if __name__ == "__main__":
    main()