from datetime import datetime, timedelta, timezone

from app.rules import Thresholds, find_anomalies

NOW = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
T = Thresholds(jump_aqi=150, jump_window_minutes=10, stuck_minutes=30, stuck_min_readings=4, silent_minutes=5)


def ago(minutes):
    return NOW - timedelta(minutes=minutes)


def rules(last, recent=None):
    return sorted((f.rule, f.sensor_id) for f in find_anomalies(last, recent or {}, NOW, T))


def test_jump():
    assert rules({1: ago(1)}, {1: [(ago(2), 80), (ago(1), 260)]}) == [("jump", 1)]


def test_stuck():
    assert rules({1: ago(1)}, {1: [(ago(m), 90) for m in (25, 15, 8, 1)]}) == [("stuck", 1)]


def test_one_silent_sensor():
    assert rules({1: ago(1), 2: ago(1), 3: ago(20)}) == [("silent", 3)]


def test_most_sensors_silent_gives_one_finding():
    assert rules({1: ago(1), 2: ago(20), 3: None}) == [("silent_most", None)]


def test_normal_readings_give_nothing():
    assert rules({1: ago(1)}, {1: [(ago(2), 80), (ago(1), 85)]}) == []


def test_outlier_is_compared_with_nearby_sensors():
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    recent = {sid: [(now, aqi)] for sid, aqi in {1: 320, 2: 90, 3: 100, 4: 110}.items()}
    times = {sid: now for sid in recent}
    limits = Thresholds(jump_aqi=150, jump_window_minutes=10, stuck_minutes=30, stuck_min_readings=4, silent_minutes=5)
    near = {1: [2, 3, 4], 2: [1, 3, 4], 3: [1, 2, 4], 4: [1, 2, 3]}
    found = find_anomalies(times, recent, now, limits, near)
    assert [(f.rule, f.sensor_id) for f in found] == [("outlier", 1)]
    assert found[0].details == {"value": 320, "neighbour_median": 100, "neighbours": 3}
    assert find_anomalies(times, recent, now, limits, {1: [2, 3]}) == []  # too few neighbours to judge
    assert find_anomalies(times, recent, now, limits) == []               # no locations: the rule is off

