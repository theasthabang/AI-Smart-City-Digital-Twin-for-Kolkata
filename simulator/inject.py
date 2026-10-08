"""Failure-injection helper for docs/failure-tests.md: publishes deliberately bad or repeated messages.

  python inject.py malformed        # bytes that are not JSON
  python inject.py unknown-sensor   # valid JSON, but sensor_id 999 does not exist
  python inject.py duplicate        # the very same reading three times
  python inject.py poison           # 2 good readings with 2 "poison" ones in between (see docs/failure-tests.md, test f)
"""
import argparse
import json
import time
from datetime import datetime, timedelta, timezone

from confluent_kafka import Producer


def main():
    p = argparse.ArgumentParser(description="Publish test messages to the readings topic")
    p.add_argument("case", choices=["malformed", "unknown-sensor", "duplicate", "poison"])
    p.add_argument("--bootstrap", default="localhost:9092")
    p.add_argument("--topic", default="sensor.readings")
    args = p.parse_args()

    producer = Producer({"bootstrap.servers": args.bootstrap, "acks": "all"})

    def send(key: str, value: str, flush: bool = True):
        producer.produce(args.topic, key=key, value=value.encode())
        if flush:
            producer.flush(10)

    now = datetime.now(timezone.utc)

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