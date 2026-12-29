"""Failure-injection helper for docs/failure-tests.md and docs/forecast.md: publishes deliberately bad, repeated or odd messages.

  python inject.py malformed        # bytes that are not JSON
  python inject.py unknown-sensor   # valid JSON, but sensor_id 999 does not exist
  python inject.py duplicate        # the very same reading three times
  python inject.py poison           # 2 good readings with 2 "poison" ones in between (see docs/failure-tests.md, test f)

Anomaly demos (see docs/forecast.md). They publish the last 35 minutes of readings, one per minute for EVERY sensor,
and give one chosen sensor (--sensor-id, default 1) the odd pattern. Stop the simulator first, or its own readings mix in:
  python inject.py jump             # the chosen sensor's AQI jumps by about 200 in its newest reading
  python inject.py stuck            # the chosen sensor sends the very same AQI (123.4) in every reading
  python inject.py silent           # the chosen sensor's newest reading is 8 minutes old, the others are fresh
  python inject.py outlier --sensor-id 2   # sensor 2 (Park Street) reads far above its neighbours the whole time
"""
import argparse
import json
import random
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from confluent_kafka import Producer

ANOMALY_CASES = ("jump", "stuck", "silent", "outlier")
DEMO_MINUTES = 35     # how far back the demo readings go (the STUCK rule looks at 30 minutes)
STUCK_VALUE = 123.4
OUTLIER_SIZE = 220     # the OUTLIER rule's default threshold is 150
JUMP_SIZE = 200       # the JUMP rule's default threshold is 150
SILENT_FOR_MIN = 8    # the SILENT rule's default threshold is 5 minutes


def anomaly_readings(case: str, sensor_ids: list[int], sensor_id: int, now: datetime) -> list[dict]:
    """Readings of the last DEMO_MINUTES minutes, oldest first, one per sensor per minute.
    Every sensor gets a calm value (about 70 to 142, varying by +/- 4). The chosen sensor gets the pattern of `case`."""
    rng = random.Random(7)  # fixed seed: the demo is the same every time
    now = now.replace(microsecond=0)
    readings = []
    for minutes_ago in range(DEMO_MINUTES, -1, -1):
        ts = now - timedelta(minutes=minutes_ago)
        for sid in sensor_ids:
            value = round(70 + (sid % 7) * 12 + rng.uniform(-4, 4), 1)
            if sid == sensor_id:
                if case == "stuck":
                    value = STUCK_VALUE
                elif case == "outlier":
                    value = round(value + OUTLIER_SIZE, 1)
                elif case == "jump" and minutes_ago == 0:
                    value = round(value + JUMP_SIZE, 1)
                elif case == "silent" and minutes_ago < SILENT_FOR_MIN:
                    continue  # no reading in the last 8 minutes
            readings.append({"sensor_id": sid, "aqi": value, "timestamp": ts.isoformat()})
    return readings


def main():
    p = argparse.ArgumentParser(description="Publish test messages to the readings topic")
    p.add_argument("case", choices=["malformed", "unknown-sensor", "duplicate", "poison", *ANOMALY_CASES])
    p.add_argument("--bootstrap", default="localhost:9092")
    p.add_argument("--topic", default="sensor.readings")
    p.add_argument("--sensor-id", type=int, default=1, help="the sensor that gets the odd pattern (jump, stuck, silent)")
    p.add_argument("--api-url", default="http://localhost:8000", help="where to ask which sensors exist (jump, stuck, silent)")
    args = p.parse_args()

    producer = Producer({"bootstrap.servers": args.bootstrap, "acks": "all"})

    def send(key: str, value: str, flush: bool = True):
        producer.produce(args.topic, key=key, value=value.encode())
        if flush:
            producer.flush(10)

    now = datetime.now(timezone.utc)

    if args.case in ANOMALY_CASES:
        try:
            ids = [f["id"] for f in requests.get(f"{args.api_url}/sensors", timeout=10).json()["features"] if f["properties"].get("type") != "air_quality_real"]
        except (requests.RequestException, KeyError, ValueError) as e:
            sys.exit(f"Can't read the sensor list from {args.api_url}: {e}\nInside Docker use --api-url http://api:8000")
        if args.sensor_id not in ids:
            sys.exit(f"--sensor-id {args.sensor_id} is not one of the sensors: {ids}")
        readings = anomaly_readings(args.case, ids, args.sensor_id, now)
        for r in readings:
            send(str(r["sensor_id"]), json.dumps(r), flush=False)
        producer.flush(30)
        print(f"sent {len(readings)} readings for {len(ids)} sensors; sensor {args.sensor_id} has the '{args.case}' pattern")
        print("\nThe consumer needs a few seconds to store them. Then run the rules once:")
        print("  docker compose exec jobs python -m app.jobs --once")
        print("See the alerts:")
        print("  docker compose exec -T db psql -U twin -d twin -c \"SELECT sensor_id, type, severity, status, message FROM alerts ORDER BY id DESC LIMIT 5\"")
        print("Clean up afterwards (removes the demo readings of this sensor; the alert resolves itself at the next run):")
        print(f"  DELETE FROM readings WHERE sensor_id = {args.sensor_id} AND timestamp > now() - interval '{DEMO_MINUTES + 10} minutes';")
        return

    if args.case == "malformed":
        send("x", "this is not json {{")
        print("sent 1 malformed message (key 'x')")

    elif args.case == "unknown-sensor":
        send("999", json.dumps({"sensor_id": 999, "aqi": 50, "timestamp": now.isoformat()}))
        print("sent 1 message for sensor_id 999 (no such sensor)")

    elif args.case == "poison":
        # Valid JSON that passes a naive check but can never be stored: an id bigger than a Postgres INTEGER,
        # and a number too small for a 4-byte REAL. Before the fix these crashed the consumer in a loop.
        # All four go out together, so they usually land in ONE batch. The timestamps are in 2001: far from the dashboard.
        good = lambda sid, aqi, sec: json.dumps({"sensor_id": sid, "aqi": aqi, "timestamp": f"2001-03-04T05:06:{sec:02d}Z"})
        send("1", good(1, 61.1, 7), flush=False)
        send("99999999999", '{"sensor_id": 99999999999, "aqi": 50, "timestamp": "2001-03-04T05:06:08Z"}', flush=False)
        send("1", '{"sensor_id": 1, "aqi": 1e-320, "timestamp": "2001-03-04T05:06:10Z"}', flush=False)
        send("2", good(2, 72.2, 9), flush=False)
        producer.flush(10)
        print("sent 4 messages: 2 good (sensor 1 aqi 61.1, sensor 2 aqi 72.2) and 2 poison (sensor_id 99999999999, aqi 1e-320)")
        print("\nCheck (expect 2 rows):")
        print("  SELECT sensor_id, aqi FROM readings WHERE timestamp < '2005-01-01' ORDER BY sensor_id;")
        print("Clean up afterwards:")
        print("  DELETE FROM readings WHERE timestamp < '2005-01-01';")

    else:
        # 90 days ago: far outside the dashboard's 24 h charts, so it can't disturb them.
        ts = (now - timedelta(days=90)).replace(microsecond=123456)
        payload = json.dumps({"sensor_id": 1, "aqi": 77.7, "timestamp": ts.isoformat()})
        send("1", payload)
        send("1", payload)   # sent immediately after: usually lands in the same batch
        time.sleep(2)
        send("1", payload)   # two seconds later: lands in a later batch
        print(f"sent the same reading 3 times (sensor 1, aqi 77.7, timestamp {ts.isoformat()})")
        print("\nCheck (expect count = 1):")
        print(f"  SELECT count(*) FROM readings WHERE sensor_id = 1 AND timestamp = '{ts.isoformat()}';")
        print("Clean up afterwards:")
        print(f"  DELETE FROM readings WHERE sensor_id = 1 AND timestamp = '{ts.isoformat()}';")


if __name__ == "__main__":
    main()