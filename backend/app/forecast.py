"""24-hour AQI forecast: the seasonal baseline. Pure functions: no database, no clock (the time is passed in).

For each of the next 24 hours: take the usual AQI of that hour of the day over the last HISTORY_DAYS days.
For the first BLEND_HOURS hours, mix in the newest reading (more for hour 1, less for hour 6).
The band is one standard deviation around the prediction. It is an estimate, not a trained model.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from statistics import fmean, pstdev

METHOD = "seasonal_baseline"
HISTORY_DAYS = 7
HORIZON_HOURS = 24
MIN_HISTORY_HOURS = 6
BLEND_HOURS = 6
AQI_MIN, AQI_MAX = 0.0, 1000.0   # the same limits as the forecasts table


@dataclass(frozen=True)
class Profile:
    by_hour: dict      # {hour of day (UTC, 0-23): [hourly averages]}
    values: list       # every hourly average that was used


@dataclass(frozen=True)
class ForecastPoint:
    target_time: datetime
    aqi_pred: float
    aqi_low: float
    aqi_high: float


@dataclass(frozen=True)
class ForecastResult:
    points: list = field(default_factory=list)
    skipped_reason: str | None = None


def floor_hour(t: datetime) -> datetime:
    """The start of the UTC hour that contains t."""
    return t.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def hourly_profile(rows, now: datetime) -> Profile:
    """rows: (hour start, average AQI) of one sensor. Only complete hours of the last HISTORY_DAYS days count."""
    end = floor_hour(now)
    start = end - timedelta(days=HISTORY_DAYS)
    by_hour, values = {}, []
    for hour, aqi in rows:
        if aqi is None or not start <= hour < end:
            continue
        by_hour.setdefault(hour.astimezone(timezone.utc).hour, []).append(aqi)
        values.append(aqi)
    return Profile(by_hour, values)


def _clamp(value: float) -> float:
    return round(min(max(value, AQI_MIN), AQI_MAX), 1)


def forecast_next_24h(profile: Profile, latest_aqi: float | None, now: datetime) -> ForecastResult:
    """latest_aqi is None when the newest reading is too old to be used."""
    if len(profile.values) < MIN_HISTORY_HOURS:
        return ForecastResult(skipped_reason=f"less than {MIN_HISTORY_HOURS} hours of history")

    points = []
    start = floor_hour(now)
    for h in range(1, HORIZON_HOURS + 1):
        target = start + timedelta(hours=h)
        same_hour = profile.by_hour.get(target.hour, [])
        # An hour of the day with no history falls back to the average of everything we have.
        usual = fmean(same_hour or profile.values)
        spread = pstdev(same_hour if len(same_hour) > 1 else profile.values)
        if latest_aqi is not None and h <= BLEND_HOURS:
            weight = (BLEND_HOURS + 1 - h) / (BLEND_HOURS + 1)
            usual = weight * latest_aqi + (1 - weight) * usual
        points.append(ForecastPoint(target, _clamp(usual), _clamp(usual - spread), _clamp(usual + spread)))
    return ForecastResult(points=points)
