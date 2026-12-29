"""Admin only: the audit log and a short health summary. Both are read-only."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from ..auth import require_admin
from ..clock import server_time
from ..db import engine

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/audit")
def audit_log(limit: int = Query(100, ge=1, le=500)):
    """The newest changes first."""
    sql = "SELECT id, at, actor_email, actor_role, action, target, details FROM audit_log ORDER BY id DESC LIMIT :limit"
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"limit": limit}).mappings().all()
    return {"server_time": server_time(), "entries": [dict(r) for r in rows]}


@router.get("/overview")
def overview():
    # LATERAL takes each sensor's newest reading through the index, so this stays quick on a large table.
    readings = """
        SELECT count(*) AS sensors,
               count(*) FILTER (WHERE r.timestamp >= now() - interval '8 hours') AS sensors_reporting,
               max(r.timestamp) AS newest_reading
        FROM sensors s
        LEFT JOIN LATERAL (SELECT timestamp FROM readings WHERE sensor_id = s.id ORDER BY timestamp DESC LIMIT 1) r ON true
    """
    alerts = """
        SELECT count(*) FILTER (WHERE status = 'active') AS active_alerts,
               count(*) FILTER (WHERE status = 'acknowledged') AS acknowledged_alerts
        FROM alerts WHERE status IN ('active', 'acknowledged')
    """
    with engine.connect() as conn:
        result = dict(conn.execute(text(readings)).mappings().one())
        result.update(conn.execute(text(alerts)).mappings().one())
        result["newest_forecast"] = conn.execute(text("SELECT max(made_at) FROM forecasts")).scalar_one()
    return result
