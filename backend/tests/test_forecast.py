from datetime import datetime, timedelta, timezone

from app.forecast import floor_hour, forecast_next_24h, hourly_profile

NOW = datetime(2026, 1, 10, 12, 30, tzinfo=timezone.utc)


def history(hours, aqi=lambda t: 100.0):
    end = floor_hour(NOW)
    return [(t, aqi(t)) for t in (end - timedelta(hours=i) for i in range(1, hours + 1))]


def test_floor_hour():
    assert floor_hour(NOW) == datetime(2026, 1, 10, 12, tzinfo=timezone.utc)


def test_less_than_six_hours_is_skipped():
    result = forecast_next_24h(hourly_profile(history(5), NOW), 100.0, NOW)
    assert result.points == [] and "history" in result.skipped_reason


def test_gives_24_hours_in_order():
    points = forecast_next_24h(hourly_profile(history(48), NOW), None, NOW).points
    assert [p.target_time for p in points] == [floor_hour(NOW) + timedelta(hours=h) for h in range(1, 25)]
    assert all(p.aqi_pred == p.aqi_low == p.aqi_high == 100.0 for p in points)


def test_follows_the_usual_value_of_each_hour():
    profile = hourly_profile(history(72, lambda t: float(t.hour * 10)), NOW)
    points = forecast_next_24h(profile, None, NOW).points
    assert all(p.aqi_pred == p.target_time.hour * 10 for p in points)


def test_the_newest_reading_is_blended_into_the_first_six_hours_only():
    points = forecast_next_24h(hourly_profile(history(48), NOW), 170.0, NOW).points
    assert points[0].aqi_pred == 160.0 and points[5].aqi_pred == 110.0 and points[6].aqi_pred == 100.0


def test_old_and_unfinished_hours_are_ignored():
    rows = history(10) + [(floor_hour(NOW) - timedelta(days=8), 900.0), (floor_hour(NOW), 900.0)]
    assert hourly_profile(rows, NOW).values == [100.0] * 10


def test_values_stay_inside_the_table_limits():
    profile = hourly_profile(history(48, lambda t: 0.0 if t.hour % 2 else 1000.0), NOW)
    assert all(0 <= p.aqi_low <= p.aqi_pred <= p.aqi_high <= 1000
               for p in forecast_next_24h(profile, 1000.0, NOW).points)
