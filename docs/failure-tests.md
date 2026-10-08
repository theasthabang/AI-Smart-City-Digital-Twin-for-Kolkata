# Failure tests

Each test breaks something on purpose and shows what the pipeline does. Run commands from the
project root unless noted. Numbers and timestamps will differ a little on your machine.

## Setup (once)

- Terminal 1: `docker compose up -d`, then `cd backend` and `uvicorn app.main:app --reload`
- Terminal 2: `cd backend` and `python -m app.consumer`
- Terminal 3: `cd simulator` and `python generate_data.py`

Wait a minute. The consumer prints a `"event": "batch"` line about every 5 s, with `size: 20, inserted: 20`.

---

## (a) Stop the consumer for 2 minutes, then catch up with no data loss

1. Note the time (this is T0):
````
   docker compose exec -T db psql -U twin -d twin -At -c "SELECT now()"
````
2. Stop the consumer with Ctrl+C in terminal 2.
   **Expected:** its last log line is `"event": "stopped"`. The simulator keeps printing `sent 20 readings`.
3. Wait 2 minutes. On the dashboard, markers turn grey after 2 minutes, because the data is now stale.
4. Check the lag (see test d). **Expected:** total LAG is about 480 to 500 (a send of 20 readings every
   5 s for 2 minutes), and the consumer group shows "no active members".
5. Start the consumer again (`python -m app.consumer`).
   **Expected:** a few big batches, then back to 20 every 5 s. In my run:
   `size 200`, `size 200`, `size 140`, then `size 20`, with `inserted` equal to `size` and `duplicates: 0`.
6. Check the lag again. **Expected:** LAG 0 to about 20.
7. Prove nothing was lost. Replace `<T0>` with the value from step 1, for example `2026-10-03 13:19:29+00`:
````
   docker compose exec -T db psql -U twin -d twin -c "SELECT count(*) AS rows, round(max(extract(epoch FROM gap))::numeric, 1) AS max_gap_seconds FROM (SELECT timestamp - lag(timestamp) OVER (ORDER BY timestamp) AS gap FROM readings WHERE sensor_id = 1 AND timestamp >= '<T0>') g"
   docker compose exec -T db psql -U twin -d twin -c "SELECT min(n) AS fewest_rows, max(n) AS most_rows FROM (SELECT count(*) n FROM readings WHERE timestamp >= '<T0>' GROUP BY sensor_id) s"
````
   **Expected:** `max_gap_seconds` is about 5.0 (a loss would show a gap of about 120). `fewest_rows` equals
   `most_rows` for all 20 sensors (they can differ by 1 if a send was in progress).

---

## (b) Malformed JSON and an unknown sensor go to the dead-letter topic

1. Send the bad messages:
````
   cd simulator
   python inject.py malformed
   python inject.py unknown-sensor
````
2. Look at the consumer log. **Expected:** two `dead_letter` events with `reason` `invalid_json` and
   `unknown_sensor`, and a `batch` line with `dead_lettered` of 2 (or 1 + 1 if they landed in separate
   batches). The next batches are normal, so the stream was never blocked. With the simulator running,
   the unknown-sensor message shows up inside a batch with `inserted` still equal to the valid count.
   The consumer also logs a `batch_refused_retrying_row_by_row` warning, then only that one message is dead-lettered.
3. Read the dead-letter topic:
````
   docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic sensor.readings.dlq --from-beginning --timeout-ms 5000 --property print.key=true --property print.headers=true
````
   **Expected:** two messages. Each line shows headers (`dlq.reason`, `dlq.detail`, `dlq.source_topic`,
   `dlq.source_partition`, `dlq.source_offset`, `dlq.failed_at`), then the key, then the payload EXACTLY as
   sent: `this is not json {{` and `{"sensor_id": 999, "aqi": 50, "timestamp": "..."}`.

---

## (c) The same reading twice: only one row

1. ```
   cd simulator
   python inject.py duplicate
````
   It prints a check query and a cleanup query. It sends the same message 3 times (2 at once, 1 two seconds later).
2. Run the printed `SELECT count(*)` through psql:
````
   docker compose exec -T db psql -U twin -d twin -c "<the SELECT it printed>"
````
   **Expected:** `count = 1`.
3. **Expected in the consumer log:** `inserted: 1, duplicates: 1` (usually one batch, `size: 2`), and later
   `inserted: 0, duplicates: 1` (`size: 1`). Duplicates are not errors, so `dead_lettered` stays 0.
4. Run the printed `DELETE` to clean up.

Optional, the same through the API (use `http://localhost:8000/docs` on PowerShell). Send this body twice to
`POST /readings/bulk`:
`[{"sensor_id": 2, "aqi": 50, "timestamp": "2026-01-01T00:00:00Z"}]`
**Expected:** first `{"inserted": 1, "duplicates_ignored": 0}`, second `{"inserted": 0, "duplicates_ignored": 1}`.
Clean up: `DELETE FROM readings WHERE sensor_id = 2 AND timestamp = '2026-01-01T00:00:00Z'`.

---

## (d) Consumer lag

````
docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --group db-writer
````
**Expected:** one row per partition (0, 1, 2). `CURRENT-OFFSET` is the committed offset (the next message
to read), `LOG-END-OFFSET` is the newest message, and `LAG` is the difference.
- Consumer running: LAG is 0 to about 40.
- Consumer stopped: a message that there are no active members, and LAG grows by about 20 every 5 s.
- After restart: LAG falls back to about 0 within seconds.

---

## (e) Bonus: the database goes down

1. `docker compose stop db`
2. **Expected:** the consumer logs `database_unavailable` with `retry_in_s` 1, 2, 4, 8, then 15. LAG grows. Nothing is committed.
3. `docker compose start db`
4. **Expected:** the next `batch` line shows `inserted` equal to everything that was waiting, with a large
   `duration_ms` (it includes the waiting). LAG returns to 0.
````

## Run it

````
# 1. stop the consumer, then migrate your existing DB (command above)
# 2. restart the API and the consumer: the code changed, no new packages
cd backend && uvicorn app.main:app --reload
cd backend && python -m app.consumer
````
Then work through `docs/failure-tests.md`.

## What I tested

All of these passed in my run:

- **Migration:** removed 3 duplicates from 6 rows and kept the lowest ids. A direct duplicate insert is now refused, and re-running it was a no-op.
- **Backfill:** `size 140, inserted 140` with the invariant holding. Replaying the whole topic with a new group gave `inserted 0, duplicates 140` and the row count didn't change.
- **Mixed batch** (3 valid, an unknown sensor, `aqi` 5000, `NaN`, non-UTF-8 bytes): the 3 valid rows were saved and the 4 bad ones dead-lettered with the right reasons. I read the DLQ back and the payloads were byte-identical, including the non-UTF-8 and the odd-spacing one.
- **Duplicates:** the same reading 3 times left 1 row. The API gave `{"inserted":2,"duplicates_ignored":1}`, then `{"inserted":0,...}` on repeat. Two identical `--sink http --backfill 1` runs gave no errors.
- **Stop the consumer for about 2 minutes:** LAG reached 500. After restart the batches were 200, 200, 140 then 20s. Every sensor had the same row count and the largest gap was 5.0 s, so nothing was lost.
- **DB outage:** the consumer retried with backoff at 1, 2 and 4 s, and lag stayed at 25 and nothing was committed while the DB was down. After the DB returned it saved all 25 rows and lag went to 0.

## Not tested, and things to know

- **Not tested:** the real `apache/kafka` container, the Kafka CLI commands in the docs (the output descriptions there are from the tools' usual format), and a failure while publishing to the DLQ.
- **DLQ topic:** it is created on the first dead letter, with 3 partitions from the compose setting. Read it only after something has been dead-lettered, or the console consumer says the topic doesn't exist.
- **DLQ repeats:** the DLQ is at-least-once too. After a crash you may see a dead letter twice.
- **Replaying DLQ messages** needs a small tool, and nothing is built for that yet.
- **Next:** Task 3 of the plan is live updates, where the API pushes new readings to the browser over SSE. Say go when you're ready.

<!-- Append this to the end of docs/failure-tests.md, after test (e). -->

---

## (f) Poison messages: values the database cannot store

Some messages are valid JSON and look fine, but can never be stored: a `sensor_id` bigger than a Postgres
INTEGER (`99999999999`), or a number too small for the 4-byte REAL column (`1e-320`). Before the fix these made the
consumer crash, restart, re-read the same uncommitted batch and crash again, forever. They must now be set
aside in the dead-letter topic without stopping anything.

1. Send two good and two poison messages:
   ```
   cd simulator
   python inject.py poison
   ```
2. Look at the consumer log (`docker compose logs consumer --tail 20`).
   **Expected:**
   - two `dead_letter` events with `reason` `validation_failed` (the detail names `sensor_id` and `aqi`),
   - one `batch` line with `inserted: 2`, `dead_lettered: 2`,
   - no restart: `docker compose ps` shows `consumer` Up with the same uptime as before.
3. Check the good rows:
   ```
   docker compose exec -T db psql -U twin -d twin -c "SELECT sensor_id, aqi FROM readings WHERE timestamp < '2005-01-01' ORDER BY sensor_id"
   ```
   **Expected:** exactly two rows, `1 | 61.1` and `2 | 72.2`.
4. Read the dead-letter topic:
   ```
   docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic sensor.readings.dlq --from-beginning --timeout-ms 5000 --property print.headers=true
   ```
   **Expected:** the two poison payloads, byte for byte as sent, with `dlq.reason:validation_failed` in the headers.
5. Check the lag (test d). **Expected:** LAG 0, so the offsets were committed.
6. Clean up: `docker compose exec -T db psql -U twin -d twin -c "DELETE FROM readings WHERE timestamp < '2005-01-01'"`

Same values through the API (use `http://localhost:8000/docs` if `curl` is awkward in PowerShell), `POST /readings/bulk`:
`[{"sensor_id": 99999999999, "aqi": 50}]` or `[{"sensor_id": 1, "aqi": 1e-320}]`
**Expected:** HTTP **422** with a JSON error (never 500), and nothing is saved, even if the same request also contains good readings.

If a value ever gets past validation and the database refuses it, the consumer dead-letters it with `reason`
`db_rejected` instead of crashing (the automated tests cover this path too).

### Automated version of tests (b), (c) and (f)

```
docker compose build tests
docker compose run --rm tests
```