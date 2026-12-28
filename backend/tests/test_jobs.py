"""One full run of the jobs against the real database (skipped if it is not running).
Everything happens in the year 2003, inside a transaction that is rolled back, so no real row changes."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app import jobs

NOW = datetime(2003, 1, 10, 12, 0, tzinfo=timezone.utc)


class RollbackEngine:
    def __init__(self, conn):
        self.conn = conn

    @contextmanager
    def begin(self):
        yield self.conn


def test_one_run_writes_forecasts_and_one_alert_each_time(engine):
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            conn.execute(text("DELETE FROM alerts WHERE status <> 'resolved'"))   # undone by the rollback
            conn.execute(text("INSERT INTO readings (sensor_id, aqi, timestamp) VALUES (1, 260, :t)"),
                         [{"t": NOW - timedelta(minutes=m)} for m in range(1, 8 * 60, 20)])
            first = jobs.run_once(RollbackEngine(conn), NOW)
            again = jobs.run_once(RollbackEngine(conn), NOW)
            open_forecast = conn.execute(text(
                "SELECT count(*) FROM alerts WHERE sensor_id = 1 AND type = 'forecast' AND status = 'active' "
                "AND dedupe_key LIKE 'forecast:1:2003-%'")).scalar_one()
        finally:
            transaction.rollback()
    assert first.forecast_rows == 24 and again.forecast_rows == 0
    assert open_forecast == 1 and first.alerts_created >= 1
