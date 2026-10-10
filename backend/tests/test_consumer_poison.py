"""The consumer must survive poison messages: set them aside in the dead-letter topic, save the good
rows from the SAME batch, and commit offsets. Needs the database and Kafka."""
import json
import threading

import pytest
from pydantic import AwareDatetime, BaseModel, Field

from backend.tests.conftest import offsets, produce, read_dlq, running_consumer, wait_until


def reading(sensor_id, aqi, second):
    return json.dumps({"sensor_id": sensor_id, "aqi": aqi, "timestamp": f"2001-03-04T05:06:{second:02d}Z"}).encode()


GOOD_1 = ("1", reading(1, 61.1, 7))
GOOD_2 = ("2", reading(2, 72.2, 9))
GOOD_3 = ("3", reading(3, 83.3, 11))   # sent AFTER the poison: proves the consumer is still alive
POISON_ID = ("99999999999", b'{"sensor_id": 99999999999,   "aqi": 50, "timestamp": "2001-03-04T05:06:08Z"}')   # odd spacing on purpose
POISON_TINY = ("1", b'{"sensor_id": 1, "aqi": 1e-320, "timestamp": "2001-03-04T05:06:10Z"}')
POISON_TIME = ("1", b'{"sensor_id": 1, "aqi": 5, "timestamp": "0001-01-01T00:00:00+05:30"}')


def saved(old_rows):
    return [(s, round(a, 1)) for s, a in old_rows()]


def test_poison_goes_to_dlq_good_rows_saved_offsets_committed(engine, kafka, topics, monkeypatch, old_rows):
    batch = [GOOD_1, POISON_ID, POISON_TINY, POISON_TIME, GOOD_2]
    produce(topics["main"], batch)
    with running_consumer(monkeypatch, topics) as (thread, errors):
        assert wait_until(lambda: len(old_rows()) == 2), f"good rows were not saved: {saved(old_rows)}"
        produce(topics["main"], [GOOD_3])                       # a later message, after the poison
        assert wait_until(lambda: len(old_rows()) == 3), "the consumer stopped processing after the poison"
        assert wait_until(lambda: offsets(topics)[0] == offsets(topics)[1] == 6), f"offsets not committed: {offsets(topics)}"
        assert thread.is_alive() and errors == []                # it never crashed

    assert saved(old_rows) == [(1, 61.1), (2, 72.2), (3, 83.3)]

    dlq = read_dlq(topics, expected=3)
    assert len(dlq) == 3
    by_payload = {value: headers for _, value, headers in dlq}
    for _, payload in (POISON_ID, POISON_TINY, POISON_TIME):
        assert payload in by_payload, "the original bytes must arrive untouched"
        assert by_payload[payload]["dlq.reason"] == "validation_failed"
        assert by_payload[payload]["dlq.source_topic"] == topics["main"]


class LaxReading(BaseModel):
    """The OLD, unbounded rules. Used to push poison past validation so it reaches the database."""
    sensor_id: int
    aqi: float = Field(ge=0, le=1000, allow_inf_nan=False)
    pm25: float | None = None
    temperature: float | None = None
    timestamp: AwareDatetime | None = None


def test_database_data_error_is_dead_lettered_as_db_rejected(engine, kafka, topics, monkeypatch, old_rows):
    """The defence layer: even if validation misses a value, DataError must not crash the consumer."""
    from app import consumer

    monkeypatch.setattr(consumer, "ReadingIn", LaxReading)
    produce(topics["main"], [GOOD_1, POISON_ID, POISON_TINY, GOOD_2])
    with running_consumer(monkeypatch, topics) as (thread, errors):
        assert wait_until(lambda: len(old_rows()) == 2), "the good rows of the same batch were not saved"
        assert wait_until(lambda: offsets(topics)[0] == offsets(topics)[1] == 4), f"offsets not committed: {offsets(topics)}"
        assert thread.is_alive() and errors == [], f"the consumer crashed: {errors}"

    assert saved(old_rows) == [(1, 61.1), (2, 72.2)]
    dlq = read_dlq(topics, expected=2)
    assert sorted(h["dlq.reason"] for _, _, h in dlq) == ["db_rejected", "db_rejected"]
    assert {v for _, v, _ in dlq} == {POISON_ID[1], POISON_TINY[1]}


def test_write_batch_row_by_row_keeps_good_rows(engine, old_rows):
    """Unit test of the database layer: a batch with two poison rows."""
    from datetime import datetime, timezone

    from app import consumer

    def row(sensor_id, aqi, second):
        return {"sensor_id": sensor_id, "aqi": aqi, "pm25": None, "temperature": None,
                "ts": datetime(2001, 3, 4, 5, 6, second, tzinfo=timezone.utc)}

    valid = [consumer.Valid(object(), r) for r in (row(1, 61.1, 7), row(99999999999, 50, 8), row(1, 1e-320, 9), row(2, 72.2, 10))]
    inserted, rejected = consumer.write_batch(valid, threading.Event())

    assert inserted == 2
    assert [d.reason for d in rejected] == ["db_rejected", "db_rejected"]
    assert saved(old_rows) == [(1, 61.1), (2, 72.2)]