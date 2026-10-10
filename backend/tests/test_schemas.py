"""ReadingIn: the rules that keep poison values out. No database or Kafka needed."""
import pytest
from pydantic import ValidationError

from app.schemas import ReadingIn


def check(body: str):
    return ReadingIn.model_validate_json(body)


@pytest.mark.parametrize("body", [
    '{"sensor_id": 99999999999, "aqi": 50}',            # bigger than a Postgres INTEGER
    '{"sensor_id": 2147483648, "aqi": 50}',             # one above the maximum
    '{"sensor_id": 0, "aqi": 50}',
    '{"sensor_id": -1, "aqi": 50}',
    '{"sensor_id": 1, "aqi": 1e-320}',                  # too small for a 4-byte REAL
    '{"sensor_id": 1, "aqi": 5e-7}',                    # below 1e-6 and not exactly 0
    '{"sensor_id": 1, "aqi": 5, "pm25": 1e-320}',
    '{"sensor_id": 1, "aqi": 5, "temperature": -1e-320}',
    '{"sensor_id": 1, "aqi": NaN}',                     # existing rules still hold
    '{"sensor_id": 1, "aqi": Infinity}',
    '{"sensor_id": 1, "aqi": 1001}',
    '{"sensor_id": 1, "aqi": -1}',
    '{"sensor_id": 1, "aqi": 5, "pm25": 1001}',
    '{"sensor_id": 1, "aqi": 5, "temperature": 71}',
    '{"sensor_id": 1, "aqi": 5, "timestamp": "0001-01-01T00:00:00+05:30"}',  # overflows when converted to UTC
    '{"sensor_id": 1, "aqi": 5, "timestamp": "1999-12-31T23:59:59Z"}',
    '{"sensor_id": 1, "aqi": 5, "timestamp": "2999-01-01T00:00:00Z"}',
    '{"sensor_id": 1, "aqi": 5, "timestamp": "2026-01-01T00:00:00"}',      # no timezone
])
def test_rejected(body):
    with pytest.raises(ValidationError):
        check(body)


@pytest.mark.parametrize("body", [
    '{"sensor_id": 1, "aqi": 50}',
    '{"sensor_id": 2147483647, "aqi": 50}',             # the largest valid id
    '{"sensor_id": 1, "aqi": 0}',                       # exactly 0 is fine
    '{"sensor_id": 1, "aqi": 1e-6}',                    # the smallest allowed size
    '{"sensor_id": 1, "aqi": 5, "pm25": 0, "temperature": -49.5}',
    '{"sensor_id": 1, "aqi": 5, "timestamp": "2001-03-04T05:06:07+05:30"}',
])
def test_accepted(body):
    check(body)