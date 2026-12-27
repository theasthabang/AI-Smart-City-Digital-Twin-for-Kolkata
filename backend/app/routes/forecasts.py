from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from ..db import engine

router = APIRouter(tags=["forecast"])


class ForecastRow(BaseModel):
    target_time: datetime  # UTC: the hour that is predicted
    aqi_pred: float
    aqi_low: float | None
    aqi_high: float | None
    method: str
    made_at: datetime      # UTC: when this forecast was made


@router.get("/sensors/{sensor_id}/forecast", response_model=list[ForecastRow])
def sensor_forecast(sensor_id: int):
    """The newest forecast of one sensor (all rows that share the latest made_at), oldest hour first.
    An empty list means no forecast has been made yet. It is an estimate from a seasonal baseline, see docs/forecast.md."""
    sql = """
        SELECT target_time, aqi_pred, aqi_low, aqi_high, method, made_at
        FROM forecasts
        WHERE sensor_id = :sensor_id
          AND made_at = (SELECT max(made_at) FROM forecasts WHERE sensor_id = :sensor_id)
        ORDER BY target_time
    """
    with engine.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM sensors WHERE id = :id"), {"id": sensor_id}).first()
        if exists is None:
            raise HTTPException(status_code=404, detail=f"sensor {sensor_id} not found")
        rows = conn.execute(text(sql), {"sensor_id": sensor_id}).mappings().all()
    return [dict(r) for r in rows]