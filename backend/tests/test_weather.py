from datetime import datetime, timezone

from app.weather import parse_hourly


def test_parse_hourly_reads_utc_and_skips_gaps():
    payload = {"hourly": {"time": ["2026-12-28T00:00", "2026-12-28T01:00"],
                          "temperature_2m": [18.4, None]}}
    assert parse_hourly(payload) == {datetime(2026, 12, 28, 0, tzinfo=timezone.utc): 18.4}
