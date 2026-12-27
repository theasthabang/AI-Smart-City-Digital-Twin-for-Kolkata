"""GET /sensors/{id}/forecast, GET /alerts and POST /alerts/{id}/acknowledge, with the real database.
The test rows are dated 2098-2099 (always the newest) and tagged 'TEST', and they are deleted afterwards."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app

client = TestClient(app, raise_server_exceptions=False)  # no "with": the Kafka broadcaster is not started


def wipe(engine):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM alerts WHERE dedupe_key LIKE 'test:%'"))
        conn.execute(text("DELETE FROM forecasts WHERE made_at >= '2098-01-01'"))
        conn.execute(text("DELETE FROM sensors WHERE name = 'TEST-SENSOR'"))


@pytest.fixture
def clean(engine):
    wipe(engine)
    yield
    wipe(engine)


def mine(response):
    """Only the alerts these tests made (a running system may have real ones too)."""
    return [a for a in response.json()["alerts"] if a["message"].startswith("TEST")]


# ---- forecast ----

def test_forecast_of_an_unknown_sensor_is_404(engine):
    assert client.get("/sensors/999999/forecast").status_code == 404
    assert client.get("/sensors/99999999999/forecast").status_code == 404


def test_forecast_is_an_empty_list_while_there_is_none_yet(engine, clean):
    with engine.begin() as conn:
        new_id = conn.execute(text(
            "INSERT INTO sensors (name, location) VALUES ('TEST-SENSOR', ST_SetSRID(ST_MakePoint(88.4, 22.6), 4326)) RETURNING id"
        )).scalar_one()
    r = client.get(f"/sensors/{new_id}/forecast")
    assert r.status_code == 200 and r.json() == []


def test_forecast_returns_the_rows_of_the_latest_made_at_only(engine, clean):
    old, new = datetime(2098, 1, 1, tzinfo=timezone.utc), datetime(2099, 1, 1, tzinfo=timezone.utc)
    rows = [{"made": old, "t": old + timedelta(hours=h), "p": 500.0} for h in (1, 2)] + \
           [{"made": new, "t": new + timedelta(hours=h), "p": 10.0 * h} for h in (3, 1, 2)]   # inserted out of order
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO forecasts (sensor_id, made_at, target_time, aqi_pred, aqi_low, aqi_high) VALUES (1, :made, :t, :p, :p - 5, :p + 5)"
        ), rows)
    r = client.get("/sensors/1/forecast")
    assert r.status_code == 200
    body = r.json()
    assert [row["aqi_pred"] for row in body] == [10.0, 20.0, 30.0]                    # the newest forecast, oldest hour first
    assert set(body[0]) == {"target_time", "aqi_pred", "aqi_low", "aqi_high", "method", "made_at"}
    assert body[0]["aqi_low"] == 5.0 and body[0]["aqi_high"] == 15.0 and body[0]["method"] == "seasonal_baseline"
    assert {row["made_at"] for row in body} == {"2099-01-01T00:00:00Z"}


# ---- alerts ----

def add_alert(engine, tag, status, alert_type, sensor_id, created):
    with engine.begin() as conn:
        return conn.execute(text("""
            INSERT INTO alerts (sensor_id, type, severity, message, status, details, dedupe_key, created_at)
            VALUES (:sensor_id, :type, 'warning', :message, :status, CAST('{"peak": 250}' AS jsonb), :key, :created)
            RETURNING id
        """), {"sensor_id": sensor_id, "type": alert_type, "message": f"TEST {tag}", "status": status,
               "key": f"test:{tag}", "created": created}).scalar_one()


@pytest.fixture
def four_alerts(engine, clean):
    day = lambda d: datetime(2099, 1, d, tzinfo=timezone.utc)
    return {
        "A": add_alert(engine, "A", "active", "forecast", 1, day(1)),
        "B": add_alert(engine, "B", "acknowledged", "anomaly", 2, day(2)),
        "C": add_alert(engine, "C", "resolved", "anomaly", 2, day(3)),
        "D": add_alert(engine, "D", "active", "anomaly", None, day(4)),   # about all sensors
    }


def test_alerts_default_to_active_newest_first_with_the_sensor_name_and_server_time(four_alerts):
    r = client.get("/alerts")
    assert r.status_code == 200
    assert abs(datetime.fromisoformat(r.json()["server_time"]) - datetime.now(timezone.utc)) < timedelta(seconds=10)
    found = mine(r)
    assert [a["message"] for a in found] == ["TEST D", "TEST A"]               # B is acknowledged and C resolved
    assert found[0]["sensor_id"] is None and found[0]["sensor_name"] is None
    assert found[1]["sensor_name"] == "Salt Lake Sector V"
    assert set(found[1]) == {"id", "sensor_id", "sensor_name", "type", "severity", "message", "status", "details",
                             "created_at", "acknowledged_at", "resolved_at"}
    assert found[1]["details"] == {"peak": 250}


def test_alerts_can_be_filtered_by_status_and_type(four_alerts):
    both = lambda url: [a["message"] for a in mine(client.get(url))]
    assert both("/alerts?status=active&status=acknowledged") == ["TEST D", "TEST B", "TEST A"]
    assert both("/alerts?status=active,acknowledged") == ["TEST D", "TEST B", "TEST A"]
    assert both("/alerts?status=resolved&type=anomaly") == ["TEST C"]
    assert both("/alerts?type=forecast") == ["TEST A"]
    assert both("/alerts?status=active&type=") == ["TEST D", "TEST A"]             # an empty type means no filter


def test_alerts_reject_unknown_values_with_422(four_alerts):
    assert client.get("/alerts?status=bogus").status_code == 422
    assert client.get("/alerts?type=bogus").status_code == 422
    assert client.get("/alerts?limit=0").status_code == 422


def test_alerts_limit(four_alerts):
    r = client.get("/alerts?status=active,acknowledged,resolved&limit=1")
    assert [a["message"] for a in r.json()["alerts"]] == ["TEST D"]


def test_acknowledge_moves_an_active_alert_to_acknowledged(four_alerts, engine):
    r = client.post(f"/alerts/{four_alerts['A']}/acknowledge")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "acknowledged" and body["acknowledged_at"] is not None and body["sensor_name"] == "Salt Lake Sector V"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT status FROM alerts WHERE id = :id"), {"id": four_alerts["A"]}).scalar_one() == "acknowledged"


def test_acknowledging_twice_is_harmless_and_keeps_the_first_time(four_alerts):
    first = client.post(f"/alerts/{four_alerts['A']}/acknowledge").json()
    again = client.post(f"/alerts/{four_alerts['A']}/acknowledge")
    assert again.status_code == 200 and again.json()["acknowledged_at"] == first["acknowledged_at"]


def test_acknowledging_a_resolved_alert_is_409(four_alerts):
    r = client.post(f"/alerts/{four_alerts['C']}/acknowledge")
    assert r.status_code == 409 and "resolved" in r.json()["detail"]


def test_acknowledging_a_missing_alert_is_404(four_alerts):
    assert client.post("/alerts/999999999/acknowledge").status_code == 404
    assert client.post("/alerts/99999999999999999999999/acknowledge").status_code == 404