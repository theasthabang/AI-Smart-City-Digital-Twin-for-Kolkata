"""GET /city/trend: the hourly picture of the simulated sensors."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


def test_trend_is_a_list_in_time_order(engine):
    r = client.get("/city/trend")
    assert r.status_code == 200
    times = [row["timestamp"] for row in r.json()]
    assert times == sorted(times)


def test_hours_is_limited():
    assert client.get("/city/trend?hours=1000").status_code == 422
