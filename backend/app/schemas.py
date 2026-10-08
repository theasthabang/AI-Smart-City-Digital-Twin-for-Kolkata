from datetime import datetime, timedelta, timezone
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, field_validator

# A sensor's clock may run a little fast; anything further ahead than this is rejected.
MAX_CLOCK_SKEW = timedelta(minutes=1)
# Nothing in this project is older than this. It also keeps timestamps inside what Python can convert.
MIN_TIMESTAMP = datetime(2000, 1, 1, tzinfo=timezone.utc)
# The largest value of a Postgres INTEGER column (sensors.id). Anything bigger can never match a sensor.
INT32_MAX = 2_147_483_647
# Numbers closer to zero than this (but not exactly 0) are rejected: the database column is a 4-byte REAL,
# which cannot hold them, and storing one raises an error that used to crash the consumer.
MIN_NONZERO = 1e-6


class ReadingIn(BaseModel):
    """One reading in the POST body / Kafka message. Invalid input becomes a 422 (API) or a dead letter (consumer)."""

    sensor_id: int = Field(ge=1, le=INT32_MAX)
    # allow_inf_nan=False: Python's JSON parser accepts the literals NaN / Infinity. Without this,
    # one such value gets stored and later breaks /sensors/latest (JSON can't represent them).
    aqi: float = Field(ge=0, le=1000, allow_inf_nan=False)
    pm25: float | None = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    temperature: float | None = Field(default=None, ge=-50, le=70, allow_inf_nan=False)
    # AwareDatetime = must include a timezone (e.g. "...Z" or "+05:30"), so local time
    # can't sneak in by mistake. Optional: if left out, the database uses now().
    timestamp: AwareDatetime | None = None

    @field_validator("aqi", "pm25", "temperature")
    @classmethod
    def not_too_small(cls, value):
        # 0 is fine; 1e-320 is not (the ge/le checks above let it through).
        if value is not None and value != 0 and abs(value) < MIN_NONZERO:
            raise ValueError(f"must be 0 or at least {MIN_NONZERO} in size")
        return value

    @field_validator("timestamp")
    @classmethod
    def sane_timestamp(cls, value):
        if value is None:
            return value
        try:
            utc = value.astimezone(timezone.utc)
        except OverflowError:
            # e.g. 0001-01-01T00:00:00+05:30 is year 0 once converted to UTC, which Python cannot represent.
            # (OverflowError is not a ValueError, so without this the request/message would crash instead of failing validation.)
            raise ValueError("timestamp is out of range")
        if utc < MIN_TIMESTAMP:
            raise ValueError("timestamp is before the year 2000")
        # A far-future timestamp would sort as the "latest" reading forever and look fresh.
        if utc > datetime.now(timezone.utc) + MAX_CLOCK_SKEW:
            raise ValueError("timestamp is in the future")
        return value


# The bulk endpoint takes a JSON array of readings (1 to 1000 per request).
ReadingsBulk = Annotated[list[ReadingIn], Field(min_length=1, max_length=1000)]