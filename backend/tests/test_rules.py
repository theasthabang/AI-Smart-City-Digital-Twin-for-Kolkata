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
