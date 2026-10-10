"""Real-time push: Kafka -> browsers over a WebSocket.

  Kafka thread --(call_soon_threadsafe)--> asyncio loop --(every ~1 s, one message)--> all browsers
"""
import asyncio
import contextlib
import json
import logging
import threading
from datetime import datetime, timezone

from confluent_kafka import TIMESTAMP_NOT_AVAILABLE, Consumer, KafkaException
from fastapi import APIRouter, WebSocket
from pydantic import ValidationError

from .config import ALLOWED_ORIGINS, KAFKA_BOOTSTRAP, KAFKA_TOPIC
from .schemas import ReadingIn

log = logging.getLogger("twin.ws")

# NOT "db-writer". Each consumer group gets its OWN full copy of the topic; members of one
# group SHARE it. A separate group means we never take messages away from the database writer.
GROUP_ID = "ws-broadcaster"
FLUSH_INTERVAL_S = 1.0  # buffer readings for about this long, then send one message
SEND_TIMEOUT_S = 2.0    # a client that can't take a message within this long is dropped
PING_INTERVAL_S = 15.0  # a {"type": "ping"} goes to every client this often. The browser treats ANY message as
                        # proof of life; with no message for ~35 s it gives up on the socket and reconnects.


class ConnectionManager:
    """Knows which browsers are connected and sends to all of them."""

    def __init__(self):
        self.clients: set[WebSocket] = set()
        # One lock per client: its messages go out one at a time, in order. Without it a ping and a readings
        # batch could be written to the same socket at the same moment.
        self._send_locks: dict[WebSocket, asyncio.Lock] = {}

    async def connect(self, ws: WebSocket):
        await ws.accept()
        # Sent BEFORE the client joins the set, so "hello" is always its first message.
        await ws.send_json({"type": "hello"})
        self.clients.add(ws)
        self._send_locks[ws] = asyncio.Lock()
        log.info("websocket client connected (%d connected)", len(self.clients))

    def disconnect(self, ws: WebSocket):
        self._send_locks.pop(ws, None)
        if ws in self.clients:
            self.clients.discard(ws)
            log.info("websocket client removed (%d connected)", len(self.clients))

    async def broadcast(self, message: dict):
        """Send to every client AT THE SAME TIME. Each send has its own short timeout, so a stuck client costs
        the others nothing; it is dropped when its timeout runs out. Returns once every send is done or dropped."""
        if not self.clients:
            return
        text = json.dumps(message)  # serialize once, not once per client
        await asyncio.gather(*(self._send(ws, text) for ws in list(self.clients)))

    async def _send(self, ws: WebSocket, text: str):
        lock = self._send_locks.setdefault(ws, asyncio.Lock())
        async with lock:
            if ws not in self.clients:  # dropped while it waited for its turn
                return
            try:
                await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S)
            except Exception:
                # Gone or too slow. Forget it, then close its socket so its handler task ends as well
                # (the close itself gets a short timeout: closing a stuck connection can also hang).
                self.disconnect(ws)
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(ws.close(code=1011), 1.0)

    async def close_all(self):
        for ws in list(self.clients):
            with contextlib.suppress(Exception):
                await ws.close(code=1001)  # 1001 = "going away"
            self.disconnect(ws)


manager = ConnectionManager()
router = APIRouter()


@router.websocket("/ws/readings")
async def readings_ws(ws: WebSocket):
    # CORS does not apply to WebSockets, so any website could otherwise open this socket from a
    # visitor's browser. Browsers always send Origin; tools like websocat or Python send none.
    origin = ws.headers.get("origin")
    if origin is not None and origin not in ALLOWED_ORIGINS:
        await ws.close(code=1008)  # 1008 = policy violation; the handshake is refused
        return
    try:
        await manager.connect(ws)
        while True:
            # We ignore what clients say, but reading is how we notice that they left.
            if (await ws.receive())["type"] == "websocket.disconnect":
                break
    except Exception:
        log.exception("websocket error")
    finally:
        manager.disconnect(ws)  # always runs, so a dead client never stays in the set


class KafkaBroadcaster:
    """Reads the readings topic in a background thread and pushes the newest reading per sensor
    to the browsers about once a second."""

    def __init__(self, manager: ConnectionManager):
        self.manager = manager
        self._stop = threading.Event()
        self._thread = None
        self._loop = None
        self._flush_task = None
        self._ping_task = None
        self._sends: set[asyncio.Task] = set()  # broadcasts in flight (kept so they are not garbage collected)
        # sensor_id -> (timestamp, reading). Only touched on the asyncio thread, so no lock is needed.
        # Keeping one entry per sensor is the "latest reading per sensor" rule, and it bounds memory.
        self._pending: dict[int, tuple[datetime, dict]] = {}

    def start(self):
        self._loop = asyncio.get_running_loop()
        self._flush_task = asyncio.create_task(self._flush_loop())
        self._ping_task = asyncio.create_task(self._ping_loop())
        self._thread = threading.Thread(target=self._consume, name="ws-kafka", daemon=True)
        self._thread.start()

    async def stop(self):
        self._stop.set()  # the thread notices within 0.5 s
        for task in (self._flush_task, self._ping_task, *self._sends):
            if task:
                task.cancel()
        await asyncio.gather(*(t for t in (self._flush_task, self._ping_task, *self._sends) if t), return_exceptions=True)
        if self._thread:
            await asyncio.to_thread(self._thread.join, 5)  # wait without freezing the event loop
        await self.manager.close_all()
        log.info("broadcaster stopped")

    def _spawn_broadcast(self, message: dict):
        """Start a broadcast WITHOUT waiting for it. The loops that call this keep their rhythm even while a slow
        client is still being timed out; that client only delays itself."""
        task = asyncio.create_task(self.manager.broadcast(message))
        self._sends.add(task)
        task.add_done_callback(self._sends.discard)

    # ---- runs on the asyncio thread -----------------------------------------
    def _on_readings(self, readings: list[tuple[int, datetime, dict]]):
        for sensor_id, ts, payload in readings:
            current = self._pending.get(sensor_id)
            if current is None or ts >= current[0]:  # keep the newest by measurement time
                self._pending[sensor_id] = (ts, payload)

    async def _flush_loop(self):
        while True:
            await asyncio.sleep(FLUSH_INTERVAL_S)
            try:
                if not self._pending:
                    continue
                batch = [reading for _, reading in self._pending.values()]
                self._pending = {}
                self._spawn_broadcast({"type": "readings", "data": batch})
            except Exception:
                log.exception("broadcast failed")  # never let this loop die

    async def _ping_loop(self):
        """The heartbeat. A browser cannot see the protocol-level pings the server may send, so without a message
        of our own a half-open connection (Wi-Fi change, laptop sleep) looks healthy forever."""
        while True:
            await asyncio.sleep(PING_INTERVAL_S)
            try:
                self._spawn_broadcast({"type": "ping"})
            except Exception:
                log.exception("ping failed")

    # ---- runs in the background thread --------------------------------------
    def _consume(self):
        consumer, backoff = None, 1.0
        try:
            while not self._stop.is_set():
                try:
                    if consumer is None:
                        consumer = Consumer({
                            "bootstrap.servers": KAFKA_BOOTSTRAP,
                            "group.id": GROUP_ID,
                            # "latest": start from new messages only. Live data is worthless once old.
                            "auto.offset.reset": "latest",
                            # We never commit, so there is never a saved position to resume from and
                            # "latest" applies on EVERY start (otherwise a restart would replay a backlog).
                            "enable.auto.commit": False,
                            # If this process is killed without a clean exit, the broker only notices after
                            # this long, and a replacement gets no partitions until then. The default is
                            # 45 s; 10 s keeps the gap short (the broker's minimum is 6 s).
                            "session.timeout.ms": 10_000,
                        })
                        consumer.subscribe([KAFKA_TOPIC])
                        log.info("broadcaster consuming %s as group %s", KAFKA_TOPIC, GROUP_ID)

                    readings = []
                    for msg in consumer.consume(num_messages=200, timeout=0.5):
                        if msg.error():
                            if msg.error().fatal():
                                raise KafkaException(msg.error())
                            log.warning("kafka error: %s", msg.error())
                            continue
                        parsed = self._parse(msg)
                        if parsed:
                            readings.append(parsed)
                    if readings:
                        # The ONLY safe way to touch asyncio objects from another thread.
                        self._loop.call_soon_threadsafe(self._on_readings, readings)
                    backoff = 1.0
                except Exception as e:
                    # Kafka down, fatal error, event loop closing...: log, rebuild the consumer, try again.
                    log.error("broadcaster error: %s; retrying in %.0fs", e, backoff)
                    if consumer is not None:
                        with contextlib.suppress(Exception):
                            consumer.close()
                        consumer = None
                    self._stop.wait(backoff)  # sleeps, but wakes immediately on shutdown
                    backoff = min(backoff * 2, 30)
        finally:
            if consumer is not None:
                with contextlib.suppress(Exception):
                    consumer.close()  # leave the group cleanly

    @staticmethod
    def _parse(msg):
        """Kafka message -> (sensor_id, timestamp, reading dict), or None to skip it.
        Invalid messages are skipped here; the db-writer is the one that dead-letters them."""
        try:
            r = ReadingIn.model_validate_json(msg.value())
        except ValidationError:
            return None
        ts = r.timestamp
        if ts is None:
            ts_type, ts_ms = msg.timestamp()  # fall back to when Kafka recorded the message
            ts = (datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
                  if ts_type != TIMESTAMP_NOT_AVAILABLE else datetime.now(timezone.utc))
        ts = ts.astimezone(timezone.utc)
        return r.sensor_id, ts, {
            "sensor_id": r.sensor_id,
            "aqi": r.aqi,
            "pm25": r.pm25,
            "temperature": r.temperature,
            "timestamp": ts.isoformat(),  # UTC
        }