from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from ..audit import record
from ..auth import require_staff
from ..clock import server_time
from ..db import engine

router = APIRouter(tags=["alerts"])

STATUSES = ("active", "acknowledged", "resolved")
TYPES = ("forecast", "anomaly")

# The alert plus the name of its sensor (NULL for an alert about all sensors).
ALERT_SQL = """
    SELECT a.id, a.sensor_id, s.name AS sensor_name, a.type, a.severity, a.message, a.status, a.details,
           a.created_at, a.acknowledged_at, a.resolved_at
    FROM alerts a
    LEFT JOIN sensors s ON s.id = a.sensor_id
"""


class AlertOut(BaseModel):
    id: int
    sensor_id: int | None
    sensor_name: str | None
    type: str
    severity: str
    message: str
    status: str
    details: dict
    created_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None


class AlertsOut(BaseModel):
    server_time: str  # the server's clock, like /sensors/latest, so the dashboard can show "x minutes ago" correctly
    alerts: list[AlertOut]


def _statuses(values: list[str]) -> list[str]:
    """?status=active&status=acknowledged or ?status=active,acknowledged. Default: active."""
    result = []
    for value in values:
        for part in (p.strip() for p in value.split(",")):
            if not part:
                continue
            if part not in STATUSES:
                raise HTTPException(status_code=422, detail=f"unknown status '{part}', use one of: {', '.join(STATUSES)}")
            if part not in result:
                result.append(part)
    return result or ["active"]


@router.get("/alerts", response_model=AlertsOut)
def list_alerts(
    status: list[str] = Query(["active"]),
    alert_type: str | None = Query(None, alias="type"),
    limit: int = Query(100, ge=1, le=500),
):
    """Alerts with their sensor name, newest first. ?status=active (default), ?type=forecast or ?type=anomaly (optional)."""
    statuses = _statuses(status)
    alert_type = (alert_type or "").strip() or None  # "?type=" (empty) means no filter
    if alert_type is not None and alert_type not in TYPES:
        raise HTTPException(status_code=422, detail=f"unknown type '{alert_type}', use one of: {', '.join(TYPES)}")
    sql = ALERT_SQL + """
        WHERE a.status = ANY(:statuses) AND (CAST(:type AS text) IS NULL OR a.type = CAST(:type AS text))
        ORDER BY a.created_at DESC, a.id DESC
        LIMIT :limit
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"statuses": statuses, "type": alert_type, "limit": limit}).mappings().all()
    return {"server_time": server_time(), "alerts": [dict(r) for r in rows]}


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(alert_id: int, user: dict = Depends(require_staff)):
    """Mark an alert as seen: active -> acknowledged. 404 if it does not exist, 409 if it is already resolved.
    Acknowledging an alert that is already acknowledged changes nothing and is not an error."""
    with engine.begin() as conn:
        row = conn.execute(text("SELECT status FROM alerts WHERE id = :id FOR UPDATE"), {"id": alert_id}).first()
        if row is None:
            raise HTTPException(status_code=404, detail=f"alert {alert_id} not found")
        if row.status == "resolved":
            raise HTTPException(status_code=409, detail="alert is already resolved")
        if row.status == "active":
            conn.execute(
                text("UPDATE alerts SET status = 'acknowledged', acknowledged_at = now() WHERE id = :id"), {"id": alert_id}
            )
            record(conn, user, "alert.acknowledge", f"alert {alert_id}")
        alert = conn.execute(text(ALERT_SQL + " WHERE a.id = :id"), {"id": alert_id}).mappings().one()
    return dict(alert)