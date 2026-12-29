"""Shared helpers. The integration tests need the database and Kafka (docker compose up -d db kafka);
if either is unreachable they are SKIPPED with a message, they do not fail."""
import os
import threading
import time
import uuid
from contextlib import contextmanager

import pytest
from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient
from sqlalchemy import text

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")

# All test data lives in 2001-2002. Real readings are recent, so this cleanup can never touch them.
OLD_DATA = "timestamp < '2005-01-01'"


def wait_until(check, timeout=40.0, interval=0.4):
    end = time.time() + timeout
    while time.time() < end:
        value = check()
        if value:
            return value
        time.sleep(interval)
    return check()


@pytest.fixture(autouse=True)
def signed_in_as_operator(request, monkeypatch):
    """The other API tests are not about login: they act as an operator. test_auth.py checks the real rules."""
    if request.module.__name__.endswith("test_auth"):
        return
    from app.auth import require_staff, require_upload
    from app.main import app

    monkeypatch.setitem(app.dependency_overrides, require_staff, lambda: {"email": "test", "role": "operator"})
    monkeypatch.setitem(app.dependency_overrides, require_upload, lambda: None)


@pytest.fixture(scope="session")
def engine():
    from app.db import engine as eng

    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:
        pytest.skip(f"database not reachable ({type(e).__name__}); start it with: docker compose up -d db")
    return eng


@pytest.fixture(scope="session")
def kafka():
    try:
        AdminClient({"bootstrap.servers": BOOTSTRAP}).list_topics(timeout=8)
    except Exception as e:
        pytest.skip(f"Kafka not reachable at {BOOTSTRAP} ({e}); start it with: docker compose up -d kafka")
    return BOOTSTRAP


@pytest.fixture(autouse=True)
def clean_old_data(request):
    yield
    if "engine" in request.fixturenames:
        with request.getfixturevalue("engine").begin() as conn:
            conn.execute(text(f"DELETE FROM readings WHERE {OLD_DATA}"))


@pytest.fixture(autouse=True)
def clean_test_audit(request):
    """Tests act as test users; their audit rows must not show up on the real admin page."""
    yield
    if "engine" in request.fixturenames:
        with request.getfixturevalue("engine").begin() as conn:
            conn.execute(text("DELETE FROM audit_log WHERE actor_email = 'test' OR actor_email LIKE '%@test'"))


@pytest.fixture
def old_rows(engine):
    """Callable: the (sensor_id, aqi) pairs currently stored from test data."""
    def read():
        with engine.connect() as conn:
            return sorted(conn.execute(text(f"SELECT sensor_id, aqi FROM readings WHERE {OLD_DATA}")).all())
    return read


@pytest.fixture
def topics():
    tag = uuid.uuid4().hex[:8]  # a private topic + group per test: never touches the real pipeline
    return {"main": f"test.readings.{tag}", "dlq": f"test.readings.{tag}.dlq", "group": f"test-writer-{tag}"}


def produce(topic, items):
    """items: [(key, bytes), ...]. Sent exactly as given (bad payloads included)."""
    p = Producer({"bootstrap.servers": BOOTSTRAP, "acks": "all"})
    for key, value in items:
        p.produce(topic, key=key, value=value)
    assert p.flush(20) == 0


@contextmanager
def running_consumer(monkeypatch, topics):
    """Runs app.consumer.run() in a thread, on the test's private topic and group.
    Yields (thread, errors). `errors` stays empty if the consumer never crashed."""
    from app import consumer

    monkeypatch.setattr(consumer, "BOOTSTRAP", BOOTSTRAP)
    monkeypatch.setattr(consumer, "TOPIC", topics["main"])
    monkeypatch.setattr(consumer, "DLQ_TOPIC", topics["dlq"])
    monkeypatch.setattr(consumer, "GROUP_ID", topics["group"])
    stop, errors = threading.Event(), []

    def target():
        try:
            consumer.run(stop)
        except BaseException as e:  # a crash would show up here
            errors.append(e)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    try:
        yield thread, errors
    finally:
        stop.set()
        thread.join(30)
        assert not thread.is_alive(), "the consumer did not stop"


def offsets(topics):
    """(sum of committed offsets, sum of end offsets) of the test group on the main topic."""
    c = Consumer({"bootstrap.servers": BOOTSTRAP, "group.id": topics["group"], "enable.auto.commit": False})
    try:
        parts = c.list_topics(topics["main"], timeout=10).topics[topics["main"]].partitions
        tps = [TopicPartition(topics["main"], p) for p in parts]
        committed = sum(max(tp.offset, 0) for tp in c.committed(tps, timeout=10))
        end = sum(c.get_watermark_offsets(tp, timeout=10)[1] for tp in tps)
        return committed, end
    finally:
        c.close()


def read_dlq(topics, expected, timeout=30):
    """Everything in the dead-letter topic as [(key, value, {header: value})]."""
    c = Consumer({"bootstrap.servers": BOOTSTRAP, "group.id": f"{topics['group']}-dlq-reader",
                  "auto.offset.reset": "earliest", "enable.auto.commit": False, "allow.auto.create.topics": True})
    c.subscribe([topics["dlq"]])
    found, end = [], time.time() + timeout
    try:
        while time.time() < end and len(found) < expected:
            m = c.poll(1.0)
            if m is not None and not m.error():
                found.append((m.key(), m.value(), {k: v.decode() for k, v in (m.headers() or [])}))
        return found
    finally:
        c.close()