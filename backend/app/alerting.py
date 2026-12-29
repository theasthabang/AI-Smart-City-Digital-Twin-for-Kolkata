"""The life cycle of an alert: create, update, resolve. Pure functions: no database, no clock.

Forecast alerts: one open alert per sensor. warning when the predicted peak is above 200, critical above 300.
  A warning that becomes critical is resolved and a new critical alert is created, so the operator sees it again.
  An alert resolves after RESOLVE_AFTER_RUNS forecasts in a row with a peak of 200 or less.
Anomaly alerts: one open alert per rule and sensor. It resolves when the rule no longer finds the problem.
An acknowledged alert is still open, so it is never created a second time.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

WARNING_ABOVE = 200
CRITICAL_ABOVE = 300
RESOLVE_AFTER_RUNS = 3
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class Want:
    """An alert that should exist now."""
    sensor_id: int | None
    severity: str
    message: str
    details: dict
    dedupe_key: str


@dataclass(frozen=True)
class OpenAlert:
    """An alert in the database that is active or acknowledged. The field order matches the SELECT in jobs.py."""
    id: int
    sensor_id: int | None
    dedupe_key: str
    details: dict


@dataclass(frozen=True)
class Change:
    alert_id: int
    details: dict
    message: str | None = None   # None keeps the old message


@dataclass
class Plan:
    create: list = field(default_factory=list)    # [Want]
    update: list = field(default_factory=list)    # [Change]
    resolve: list = field(default_factory=list)   # [Change]


def forecast_want(sensor_id: int, name: str, points, now: datetime) -> Want | None:
    """The alert that this forecast asks for, or None if the peak is not above WARNING_ABOVE."""
    if not points:
        return None
    peak = max(points, key=lambda p: p.aqi_pred)
    if peak.aqi_pred <= WARNING_ABOVE:
        return None
    severity = "critical" if peak.aqi_pred > CRITICAL_ABOVE else "warning"
    local = peak.target_time.astimezone(IST)
    return Want(
        sensor_id=sensor_id,
        severity=severity,
        message=f"High AQI predicted at {name}: about {peak.aqi_pred:.0f} around {local:%d %b %H:%M} IST (estimate)",
        details={"peak": peak.aqi_pred, "peak_time": peak.target_time.isoformat(), "severity": severity, "below_count": 0},
        dedupe_key=f"forecast:{sensor_id}:{local:%Y-%m-%d}:{severity}",
    )


def _passed(alert: OpenAlert, now: datetime | None) -> bool:
    """True if the time this alert predicted is already over."""
    peak_time = alert.details.get("peak_time")
    return bool(now and peak_time and datetime.fromisoformat(peak_time) < now)


def plan_forecast_alerts(wants: dict, forecasted: set, open_alerts: list, now: datetime | None = None) -> Plan:
    """wants: {sensor_id: Want}. forecasted: the sensors that got a forecast in this run.
    A sensor without a forecast is left as it is: no data is not the same as good air."""
    plan = Plan()
    by_sensor = {}
    for alert in open_alerts:
        by_sensor.setdefault(alert.sensor_id, []).append(alert)

    for sensor_id, want in wants.items():
        existing = by_sensor.get(sensor_id, [])
        critical = [a for a in existing if a.details.get("severity") == "critical"]
        if not existing:
            plan.create.append(want)
        elif want.severity == "critical" and not critical:
            plan.create.append(want)
            plan.resolve += [Change(a.id, a.details) for a in existing]
        elif want.severity == "warning" and critical and all(_passed(a, now) for a in critical):
            # The critical prediction is over: close it and show what is predicted now.
            plan.create.append(want)
            plan.resolve += [Change(a.id, a.details) for a in existing]
        elif want.severity == "warning" and critical:
            # Still high, but lower. The alert stays critical and its message keeps the higher peak.
            plan.update += [Change(a.id, {**a.details, "below_count": 0, "latest_peak": want.details["peak"]})
                            for a in existing]
        else:
            plan.update += [Change(a.id, want.details, want.message) for a in existing]

    for sensor_id, existing in by_sensor.items():
        if sensor_id in wants or sensor_id not in forecasted:
            continue
        for alert in existing:
            count = alert.details.get("below_count", 0) + 1
            change = Change(alert.id, {**alert.details, "below_count": count})
            (plan.resolve if count >= RESOLVE_AFTER_RUNS else plan.update).append(change)
    return plan


def anomaly_wants(findings) -> list:
    return [
        Want(
            sensor_id=f.sensor_id,
            severity="critical" if f.rule == "silent_most" else "warning",
            message=f.message,
            details={"rule": f.rule, **f.details},
            dedupe_key=f.dedupe_key,
        )
        for f in findings
    ]


def plan_anomaly_alerts(wants: list, open_alerts: list) -> Plan:
    plan = Plan()
    open_by_key = {a.dedupe_key: a for a in open_alerts}
    for want in wants:
        if alert := open_by_key.pop(want.dedupe_key, None):
            plan.update.append(Change(alert.id, want.details, want.message))
        else:
            plan.create.append(want)
    plan.resolve = [Change(a.id, a.details) for a in open_by_key.values()]
    return plan
