"""Heartbeat and slow-client handling in app.realtime. No database or Kafka needed."""
import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import realtime
from app.main import app
from app.realtime import ConnectionManager, KafkaBroadcaster


class Healthy:
    """A client that reads everything. It records when each message arrived, and whether two sends ever overlapped."""
    def __init__(self):
        self.received, self.at = [], []
        self.in_flight = self.max_in_flight = 0
        self.closed = False

    async def send_text(self, text):
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        await asyncio.sleep(0.01)  # a little work, so two overlapping sends WOULD overlap
        self.received.append(json.loads(text))
        self.at.append(time.monotonic())
        self.in_flight -= 1

    async def close(self, code=1000):
        self.closed = True


class Stuck:
    """A client that never reads: every send to it hangs."""
    def __init__(self):
        self.closed = False

    async def send_text(self, text):
        await asyncio.sleep(3600)

    async def close(self, code=1000):
        self.closed = True


def test_stuck_client_does_not_delay_healthy_clients(monkeypatch):
    monkeypatch.setattr(realtime, "SEND_TIMEOUT_S", 0.5)

    async def scenario():
        m, stuck, good = ConnectionManager(), Stuck(), [Healthy() for _ in range(3)]
        m.clients = {stuck, *good}
        t0 = time.monotonic()
        await m.broadcast({"type": "readings", "data": []})
        return m, stuck, good, t0, time.monotonic()

    m, stuck, good, t0, t_done = asyncio.run(scenario())
    for g in good:
        assert g.at[0] - t0 < 0.2, "a healthy client had to wait for the stuck one"  # far below the 0.5 s timeout
    assert 0.45 < t_done - t0 < 1.5                      # broadcast() itself waits for the stuck client's timeout...
    assert stuck not in m.clients and stuck.closed       # ...which is then dropped and closed
    assert stuck not in m._send_locks                    # and nothing is left behind
    assert all(g in m.clients for g in good)


def test_flush_loop_keeps_its_rhythm_while_a_client_is_stuck(monkeypatch):
    monkeypatch.setattr(realtime, "FLUSH_INTERVAL_S", 0.05)
    monkeypatch.setattr(realtime, "SEND_TIMEOUT_S", 0.8)

    async def scenario():
        m, stuck, good = ConnectionManager(), Stuck(), Healthy()
        m.clients = {stuck, good}
        b = KafkaBroadcaster(m)
        flush = asyncio.create_task(b._flush_loop())
        reading = lambda aqi: (1, datetime.now(timezone.utc), {"sensor_id": 1, "aqi": aqi})
        t0 = time.monotonic()
        b._on_readings([reading(10)])
        await asyncio.sleep(0.25)
        b._on_readings([reading(20)])
        await asyncio.sleep(0.25)          # 0.5 s in: the stuck client's 0.8 s timeout has NOT expired yet
        got = [(round(t - t0, 2), msg["data"][0]["aqi"]) for t, msg in zip(good.at, good.received)]
        flush.cancel()
        for t in list(b._sends):
            t.cancel()
        await asyncio.gather(flush, *b._sends, return_exceptions=True)
        return got

    got = asyncio.run(scenario())
    assert [aqi for _, aqi in got] == [10, 20], f"both batches must reach the healthy client: {got}"
    assert got[1][0] < 0.45, f"the second batch was held back by the stuck client: {got}"


def test_ping_loop_sends_pings(monkeypatch):
    monkeypatch.setattr(realtime, "PING_INTERVAL_S", 0.05)

    async def scenario():
        m, c = ConnectionManager(), Healthy()
        m.clients = {c}
        b = KafkaBroadcaster(m)
        task = asyncio.create_task(b._ping_loop())
        await asyncio.sleep(0.33)
        task.cancel()
        await asyncio.gather(task, *b._sends, return_exceptions=True)
        return c.received

    received = asyncio.run(scenario())
    assert len(received) >= 4
    assert all(msg == {"type": "ping"} for msg in received)


def test_messages_to_one_client_never_overlap_and_keep_their_order():
    async def scenario():
        m, c = ConnectionManager(), Healthy()
        m.clients = {c}
        await asyncio.gather(
            m.broadcast({"type": "ping"}),
            m.broadcast({"type": "readings", "data": []}),
            m.broadcast({"type": "ping"}),
        )
        return c

    c = asyncio.run(scenario())
    assert c.max_in_flight == 1
    assert [msg["type"] for msg in c.received] == ["ping", "readings", "ping"]


def recv(ws, timeout=5):
    """receive_json with a deadline, so a bug fails the test instead of hanging it."""
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(ws.receive_json).result(timeout=timeout)


def test_hello_still_comes_first_then_pings_and_readings_over_a_real_websocket(monkeypatch):
    monkeypatch.setattr(realtime, "PING_INTERVAL_S", 0.2)
    # No Kafka consumer in tests: it would join the real "ws-broadcaster" group and take messages from the live API.
    monkeypatch.setattr(KafkaBroadcaster, "_consume", lambda self: None)
    with TestClient(app) as client, client.websocket_connect("/ws/readings") as ws:
        assert recv(ws) == {"type": "hello"}
        assert recv(ws) == {"type": "ping"}
        client.portal.call(realtime.manager.broadcast, {"type": "readings", "data": [{"sensor_id": 1, "aqi": 5}]})
        messages = [recv(ws) for _ in range(3)]
        assert {"type": "readings", "data": [{"sensor_id": 1, "aqi": 5}]} in messages