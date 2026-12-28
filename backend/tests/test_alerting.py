from datetime import datetime, timedelta, timezone

from app.alerting import OpenAlert, anomaly_wants, forecast_want, plan_anomaly_alerts, plan_forecast_alerts
from app.forecast import ForecastPoint
from app.rules import Finding

NOW = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)


def want(peak, sensor_id=1):
    points = [ForecastPoint(NOW + timedelta(hours=1), peak, peak, peak)]
    return forecast_want(sensor_id, "Park Street", points, NOW)


def open_from(w, alert_id=7, **extra):
    return OpenAlert(alert_id, w.sensor_id, w.dedupe_key, {**w.details, **extra})


def test_severity_bands():
    assert want(200) is None
    assert want(201).severity == "warning" and want(300).severity == "warning"
    assert want(301).severity == "critical"


def test_new_problem_is_created_once_then_updated():
    w = want(250)
    assert plan_forecast_alerts({1: w}, {1}, []).create == [w]
    plan = plan_forecast_alerts({1: w}, {1}, [open_from(w)])
    assert plan.create == [] and [c.alert_id for c in plan.update] == [7]


def test_warning_that_turns_critical_is_replaced():
    plan = plan_forecast_alerts({1: want(350)}, {1}, [open_from(want(250))])
    assert plan.create[0].severity == "critical" and [c.alert_id for c in plan.resolve] == [7]


def test_critical_that_drops_to_warning_stays_one_alert():
    plan = plan_forecast_alerts({1: want(250)}, {1}, [open_from(want(350))])
    assert plan.create == [] and plan.resolve == [] and plan.update[0].message is None


def test_resolves_after_three_good_forecasts():
    for count, resolved in ((0, False), (1, False), (2, True)):
        plan = plan_forecast_alerts({}, {1}, [open_from(want(250), below_count=count)])
        assert bool(plan.resolve) is resolved


def test_a_sensor_without_a_forecast_is_left_alone():
    plan = plan_forecast_alerts({}, set(), [open_from(want(250))])
    assert plan.create == plan.update == plan.resolve == []


def test_anomaly_life_cycle():
    wants = anomaly_wants([Finding("stuck", 3, "Unusual reading, please check")])
    assert plan_anomaly_alerts(wants, []).create == wants
    existing = OpenAlert(9, 3, "anomaly:stuck:3", {})
    assert [c.alert_id for c in plan_anomaly_alerts(wants, [existing]).update] == [9]
    assert [c.alert_id for c in plan_anomaly_alerts([], [existing]).resolve] == [9]
