"""Kafka -> PostGIS writer.   Run from backend/:   python -m app.consumer

Per batch (up to 200 messages):
  1. validate each message; invalid ones are set aside
  2. insert the valid ones in ONE transaction; if the database refuses the batch because of
     one bad row, retry row by row so only that row is set aside
  3. publish everything set aside to the dead-letter topic (DLQ), payload untouched
  4. ONLY THEN commit the offsets ("done with these messages")

Delivery is at-least-once: if we crash before step 4, Kafka re-sends the batch after restart.
The UNIQUE constraint + ON CONFLICT DO NOTHING make the repeat harmless.
"""
import logging
import os
import signal
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from confluent_kafka import TIMESTAMP_NOT_AVAILABLE, Consumer, KafkaException, Producer, TopicPartition
from psycopg import errors as pg_errors
from pydantic import ValidationError
from sqlalchemy.exc import DataError, DBAPIError, IntegrityError, OperationalError

from .db import engine
from .logs import fields, setup_logging
from .readings_repo import insert_readings
from .schemas import ReadingIn

log = logging.getLogger("twin.consumer")

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
TOPIC = os.getenv("KAFKA_TOPIC", "sensor.readings")
DLQ_TOPIC = os.getenv("KAFKA_DLQ_TOPIC", "sensor.readings.dlq")
GROUP_ID = "db-writer"
BATCH_SIZE = 200    # max messages per database transaction
BATCH_WAIT_S = 0.5  # don't wait longer than this to fill a batch (keeps latency low)


@dataclass
class Valid:
    msg: object  # the original Kafka message, kept so a later failure can dead-letter it untouched
    row: dict    # what we will insert


@dataclass
class DeadLetter:
    msg: object
    reason: str  # short code: invalid_json | validation_failed | invalid_message | unknown_sensor | db_rejected
    detail: str  # human-readable explanation


def parse(msg) -> Valid | DeadLetter:
    """Validate one Kafka message with the same Pydantic model the HTTP API uses."""
    try:
        # Also rejects NaN/Infinity, out-of-range values and future timestamps.
        reading = ReadingIn.model_validate_json(msg.value())
    except ValidationError as e:
        errors = e.errors(include_input=False, include_url=False)
        reason = "invalid_json" if errors[0]["type"] == "json_invalid" else "validation_failed"
        detail = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'message'}: {err['msg']}" for err in errors)
        return DeadLetter(msg, reason, detail)

    try:
        ts = reading.timestamp
        if ts is None:
            # No timestamp inside the message: use the time Kafka recorded when it was produced
            # (event time), NOT "now", so a late or repeated message keeps its original time.
            ts_type, ts_ms = msg.timestamp()
            if ts_type != TIMESTAMP_NOT_AVAILABLE:
                ts = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
        return Valid(msg, {
            "sensor_id": reading.sensor_id,
            "aqi": reading.aqi,
            "pm25": reading.pm25,
            "temperature": reading.temperature,
            "ts": ts.astimezone(timezone.utc) if ts else None,  # always stored as UTC
        })
    except (OverflowError, OSError, ValueError) as e:
        # A timestamp Python cannot convert. ReadingIn already rejects these, so this is a safety net:
        # one odd message must be set aside, never take the whole consumer down.
        return DeadLetter(msg, "invalid_message", f"{type(e).__name__}: {e}")


def _rejection(v: Valid, e: DBAPIError) -> DeadLetter:
    """Why the database refused ONE row, as a dead letter."""
    if isinstance(e.orig, pg_errors.ForeignKeyViolation):
        return DeadLetter(v.msg, "unknown_sensor", f"sensor_id {v.row['sensor_id']} does not exist")
    # IntegrityError (e.g. a CHECK constraint) or DataError (a value the column cannot hold)
    return DeadLetter(v.msg, "db_rejected", f"{type(e.orig).__name__}: {str(e.orig).splitlines()[0]}")


def insert_row_by_row(valid: list[Valid]) -> tuple[int, list[DeadLetter]]:
    """Slow path, used only after a batch was refused: each row gets its own transaction,
    so one bad row can't take the good ones down with it."""
    inserted, rejected = 0, []
    for v in valid:
        try:
            with engine.begin() as conn:
                inserted += insert_readings(conn, [v.row])
        except OperationalError:
            raise  # the database is down, not this row's fault: the caller retries the whole batch
        except DBAPIError as e:
            # IntegrityError and DataError are the expected ones. Catching their parent class means that
            # whatever else the database may refuse for this single row also ends up as a dead letter
            # instead of crashing the process.
            rejected.append(_rejection(v, e))
    return inserted, rejected


def write_batch(valid: list[Valid], stop: threading.Event):
    """Save the valid rows. Returns (inserted, rejected), or None if we were told to stop first.

    Retries for as long as the database is unavailable. The dead letters are only RETURNED here and
    published by the caller after the whole write succeeded, so a retry can't publish them twice.
    """
    delay = 1.0
    while True:
        try:
            try:
                with engine.begin() as conn:  # one transaction: all rows or none
                    return insert_readings(conn, [v.row for v in valid]), []
            except (IntegrityError, DataError):
                # One bad row (an unknown sensor_id, or a value the column cannot hold) fails the whole statement, and
                # retrying the same batch would fail forever. So go row by row instead.
                log.warning("batch_refused_retrying_row_by_row", extra=fields(batch_size=len(valid)))
                return insert_row_by_row(valid)
        except OperationalError as e:
            # Database down or timing out: wait and retry the SAME batch. We commit nothing and read
            # nothing new meanwhile; Kafka simply holds the messages for us.
            log.error("database_unavailable", extra=fields(error=str(e.orig).splitlines()[0], retry_in_s=delay))
            if stop.wait(delay):  # sleeps, but wakes at once on Ctrl+C
                return None
            delay = min(delay * 2, 15)


class DeadLetterQueue:
    """Publishes failed messages to the DLQ topic. It must never stall the main stream."""

    def __init__(self, bootstrap: str, topic: str):
        self.topic = topic
        self.producer = Producer({
            "bootstrap.servers": bootstrap,
            "acks": "all",
            "enable.idempotence": True,
            "message.timeout.ms": 10_000,  # never wait longer than 10 s for any one message
        })

    def publish(self, dead_letters: list[DeadLetter]) -> int:
        """Returns how many were stored. Failures are logged loudly but never raised."""
        failed = []
        for dl in dead_letters:
            msg = dl.msg
            try:
                self.producer.produce(
                    self.topic,
                    key=msg.key(),
                    value=msg.value(),  # the ORIGINAL bytes, untouched (even if they aren't valid JSON)
                    # Facts about the failure travel in headers, so the payload itself stays pristine.
                    headers=[
                        ("dlq.reason", dl.reason),
                        ("dlq.detail", dl.detail[:500]),
                        ("dlq.source_topic", msg.topic()),
                        ("dlq.source_partition", str(msg.partition())),
                        ("dlq.source_offset", str(msg.offset())),
                        ("dlq.failed_at", datetime.now(timezone.utc).isoformat()),
                    ],
                    on_delivery=lambda err, _m, dl=dl: failed.append(dl) if err else None,
                )
            except BufferError:  # the producer's local queue is full
                failed.append(dl)
        self.producer.flush(15)
        for dl in failed:
            # Last resort: we can't block the stream, so record enough in the log to recover by hand.
            payload = (dl.msg.value() or b"")[:300].decode("utf-8", errors="replace")
            log.error("dlq_publish_failed", extra=fields(
                reason=dl.reason, partition=dl.msg.partition(), offset=dl.msg.offset(), payload_preview=payload))
        return len(dead_letters) - len(failed)


def commit(consumer, offsets):
    """Tell Kafka which messages are finished. `offsets` = {(topic, partition): last offset handled}."""
    # A committed offset means "the NEXT message to read", hence +1.
    to_commit = [TopicPartition(t, p, last + 1) for (t, p), last in offsets.items()]
    try:
        consumer.commit(offsets=to_commit, asynchronous=False)  # wait until Kafka confirms
    except KafkaException as e:
        # Typically a rebalance: another consumer took over these partitions and will re-read the
        # batch. That is safe because inserts ignore duplicates.
        log.warning("offset_commit_failed", extra=fields(error=str(e)))


def run(stop: threading.Event | None = None):
    """Consume until `stop` is set. With no argument (normal use) Ctrl+C / SIGTERM set it.
    Tests pass their own Event and run this in a thread, where signal handlers cannot be installed."""
    if stop is None:
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())  # finish the current batch, then exit cleanly

    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP,
        "group.id": GROUP_ID,
        "enable.auto.commit": False,         # WE decide when a message counts as done
        "auto.offset.reset": "earliest",     # a brand-new group starts from the oldest message, not "now"
        "allow.auto.create.topics": True,    # start order doesn't matter: the topic is created if missing
    })
    dlq = DeadLetterQueue(BOOTSTRAP, DLQ_TOPIC)
    consumer.subscribe([TOPIC])
    log.info("started", extra=fields(topic=TOPIC, dlq_topic=DLQ_TOPIC, bootstrap=BOOTSTRAP, group=GROUP_ID))

    try:
        while not stop.is_set():
            msgs = consumer.consume(num_messages=BATCH_SIZE, timeout=BATCH_WAIT_S)
            started = time.perf_counter()

            valid, dead, offsets, size = [], [], {}, 0
            for msg in msgs:
                if msg.error():
                    if msg.error().fatal():
                        raise KafkaException(msg.error())
                    log.warning("kafka_error", extra=fields(error=str(msg.error())))
                    continue
                size += 1
                parsed = parse(msg)
                (valid if isinstance(parsed, Valid) else dead).append(parsed)
                # Every message is committed past, bad ones included, or we would re-read them forever.
                key = (msg.topic(), msg.partition())
                offsets[key] = max(offsets.get(key, -1), msg.offset())

            if not offsets:
                continue  # nothing arrived within BATCH_WAIT_S

            inserted, rejected = 0, []
            if valid:
                result = write_batch(valid, stop)
                if result is None:
                    break  # shutting down mid-retry: leave offsets uncommitted
                inserted, rejected = result
                dead += rejected
            # Valid rows the database did not store as new and did not refuse = already stored.
            duplicates = len(valid) - inserted - len(rejected)

            for dl in dead:
                log.warning("dead_letter", extra=fields(
                    reason=dl.reason, detail=dl.detail, partition=dl.msg.partition(), offset=dl.msg.offset()))
            stored_in_dlq = dlq.publish(dead) if dead else 0

            commit(consumer, offsets)  # ONLY reached after the database write AND the DLQ publish
            # Always true: size == inserted + duplicates + dead_lettered
            log.info("batch", extra=fields(
                size=size,
                inserted=inserted,
                duplicates=duplicates,
                dead_lettered=len(dead),
                dlq_publish_failed=len(dead) - stored_in_dlq,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            ))
    finally:
        consumer.close()  # leave the group cleanly so partitions are reassigned quickly
        dlq.producer.flush(5)
        log.info("stopped")


if __name__ == "__main__":
    setup_logging()
    run()