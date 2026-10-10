"""POST /readings/bulk with poison values: always a 422, never a 500, and nothing is saved."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DataError

from app.main import app

client = TestClient(app, raise_server_exceptions=False)  # no "with": the Kafka broadcaster is not started
GOOD = {"sensor_id": 1, "aqi": 61.1, "timestamp": "2001-03-04T05:06:07Z"}


@pytest.mark.parametrize("name,bad", [
    ("sensor_id 99999999999", {"sensor_id": 99999999999, "aqi": 50, "timestamp": "2001-03-04T05:06:08Z"}),
    ("sensor_id 0", {"sensor_id": 0, "aqi": 50, "timestamp": "2001-03-04T05:06:08Z"}),
    ("aqi 1e-320", {"sensor_id": 1, "aqi": 1e-320, "timestamp": "2001-03-04T05:06:08Z"}),
    ("year-1 timestamp", {"sensor_id": 1, "aqi": 5, "timestamp": "0001-01-01T00:00:00+05:30"}),
])
def test_poison_is_422_and_nothing_is_saved(engine, old_rows, name, bad):
    r = client.post("/readings/bulk", json=[GOOD, bad])  # a good reading in the SAME request
    assert r.status_code == 422, f"{name}: {r.status_code} {r.text}"
    assert "detail" in r.json()                           # a proper JSON error body, not "Internal Server Error"
    assert old_rows() == []                               # the whole request is refused: the good row is not saved either


def test_good_request_still_works(engine, old_rows):
    r = client.post("/readings/bulk", json=[GOOD, {"sensor_id": 2, "aqi": 0, "timestamp": "2001-03-04T05:06:08Z"}])
    assert r.status_code == 201 and r.json()["inserted"] == 2
    assert old_rows() == [(1, pytest.approx(61.1, rel=1e-5)), (2, 0)]


def test_largest_id_that_fits_is_a_clean_404(engine):
    r = client.post("/readings/bulk", json=[{"sensor_id": 2147483647, "aqi": 5}])
    assert r.status_code == 404                           # valid number, but no such sensor


def test_database_data_error_is_422_not_500(engine, monkeypatch):
    # The safety net: even if a value slipped past ReadingIn and the database raised DataError.
    def boom(conn, rows):
        raise DataError("INSERT ...", {}, Exception("value out of range"))

    monkeypatch.setattr("app.routes.sensors.insert_readings", boom)
    r = client.post("/readings/bulk", json=[GOOD])
    assert r.status_code == 422