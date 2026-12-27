"""Anomaly rules: simple checks on recent readings. Pure functions: no database, no clock (the time is passed in).

Every finding says "please check". None of them claims that a sensor is broken: a jump can be a real pollution
event, and a flat line can be a calm night. The rules only point a person to a place worth a look.

  JUMP    the AQI changed by more than `jump_aqi` between two readings in a row (within the last `jump_window_minutes`)
  STUCK   the very same AQI in every reading of the last `stuck_minutes`, and at least `stuck_min_readings` readings
  SILENT  no reading for more than `silent_minutes`
If more than half of all sensors are SILENT, the cause is probably the pipeline, not the sensors: we report ONE finding
for all of them instead of one per sensor.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

UNUSUAL = "Unusual reading, please check"
MOST_SILENT_MESSAGE = "No data from most sensors, check the pipeline"


@dataclass(frozen=True)
class Thresholds:
    jump_aqi: float
    jump_window_minutes: float
    stuck_minutes: float
    stuck_min_readings: int
    silent_minutes: float


@dataclass(frozen=True)
class Finding:
    rule: str                 # jump | stuck | silent | silent_most
    sensor_id: int | None     # None for silent_most (it is about all sensors)
    message: str
    details: dict = field(default_factory=dict)

    @property
    def dedupe_key(self) -> str:
        return f"anomaly:{self.rule}:{self.sensor_id if self.sensor_id is not None else 'all'}"


def check_jump(readings, now: datetime, jump_aqi: float, window_minutes: float) -> dict | None:
    """readings: (timestamp, aqi) pairs of one sensor. Returns details of the biggest jump, or None."""
    recent = sorted((ts, aqi) for ts, aqi in readings if now - timedelta(minutes=window_minutes) <= ts <= now)
    biggest = None
    for (_, before), (ts, after) in zip(recent, recent[1:]):
        change = abs(after - before)
        if change > jump_aqi and (biggest is None or change > biggest["change"]):
            biggest = {"change": round(change, 1), "from": before, "to": after, "at": ts.isoformat()}
    return biggest


def check_stuck(readings, now: datetime, minutes: float, min_readings: int) -> dict | None:
    """Returns details if every reading of the last `minutes` has the same AQI (and there are enough of them)."""
    window = [aqi for ts, aqi in readings if now - timedelta(minutes=minutes) <= ts <= now]
    if len(window) >= min_readings and len(set(window)) == 1:
        return {"value": window[0], "readings": len(window), "minutes": minutes}
    return None


def check_silent(last_reading_time: datetime | None, now: datetime, minutes: float) -> dict | None:
    """Returns details if there was no reading for more than `minutes` (or no reading at all)."""
    if last_reading_time is None:
        return {"minutes_silent": None}
    silent_for = (now - last_reading_time).total_seconds() / 60
    return {"minutes_silent": round(silent_for, 1)} if silent_for > minutes else None


def find_anomalies(last_reading_times: dict, recent_readings: dict, now: datetime, t: Thresholds) -> list[Finding]:
    """last_reading_times: {sensor_id: time of its newest reading, or None}  (every sensor must be a key).
    recent_readings: {sensor_id: [(timestamp, aqi), ...]} for the recent window."""
    silent = {sid: d for sid, last in last_reading_times.items() if (d := check_silent(last, now, t.silent_minutes))}
    most_are_silent = len(silent) * 2 > len(last_reading_times)  # strictly more than half

    findings = []
    if most_are_silent:
        findings.append(Finding(
            "silent_most", None, MOST_SILENT_MESSAGE,
            {"silent_sensors": len(silent), "all_sensors": len(last_reading_times)},
        ))
    for sid in sorted(last_reading_times):
        if sid in silent:
            if not most_are_silent:
                minutes = silent[sid]["minutes_silent"]
                how_long = "no reading yet" if minutes is None else f"no reading for {minutes:.0f} minutes"
                findings.append(Finding("silent", sid, f"{UNUSUAL} ({how_long})", silent[sid]))
            continue  # a silent sensor has nothing new to judge
        readings = recent_readings.get(sid, [])
        if jump := check_jump(readings, now, t.jump_aqi, t.jump_window_minutes):
            findings.append(Finding(
                "jump", sid,
                f"{UNUSUAL} (AQI changed by {jump['change']:g}, from {jump['from']:g} to {jump['to']:g})", jump,
            ))
        if stuck := check_stuck(readings, now, t.stuck_minutes, t.stuck_min_readings):
            findings.append(Finding(
                "stuck", sid,
                f"{UNUSUAL} (the same AQI, {stuck['value']:g}, in all {stuck['readings']} readings of the last {t.stuck_minutes:g} minutes)",
                stuck,
            ))
    return findings