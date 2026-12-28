from datetime import datetime, timedelta, timezone

from app.clock import server_time


def test_server_time_is_now_in_utc():
    value = datetime.fromisoformat(server_time())
    assert value.utcoffset() == timedelta(0)
    assert abs(datetime.now(timezone.utc) - value) < timedelta(seconds=5)
