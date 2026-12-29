"""Who may do what. Supabase is faked, and no database is needed: a refused call never reaches it."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import auth, config
from app.main import app

client = TestClient(app, raise_server_exceptions=False)
USERS = {"op": "operator", "boss": "admin", "visitor": None}


@pytest.fixture(autouse=True)
def fake_supabase(monkeypatch):
    def fetch_user(token):
        if token not in USERS:
            raise HTTPException(status_code=401, detail="sign-in is not valid or has expired")
        return {"email": f"{token}@test", "app_metadata": {"role": USERS[token]}}

    monkeypatch.setattr(auth, "fetch_user", fetch_user)
    monkeypatch.setattr(config, "INGEST_KEY", "secret-key")
    auth._cache.clear()


def as_user(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("path, body", [("/alerts/1/acknowledge", None), ("/simulate", {"main_green_s": 45}),
                                        ("/readings/bulk", [{"sensor_id": 1, "aqi": 5}])])
def test_not_signed_in_is_401_and_no_role_is_403(path, body):
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers=as_user("forged")).status_code == 401
    assert client.post(path, json=body, headers=as_user("visitor")).status_code == 403


@pytest.mark.parametrize("token", ["op", "boss"])
def test_operator_and_admin_may_simulate(token):
    assert client.post("/simulate", json={"main_green_s": 45}, headers=as_user(token)).status_code == 200


def test_an_operator_may_not_upload_readings():
    assert client.post("/readings/bulk", json=[{"sensor_id": 1, "aqi": 5}], headers=as_user("op")).status_code == 403


def test_upload_accepts_the_ingest_key_and_the_admin():
    auth.require_upload("secret-key", None)
    auth.require_upload(None, "Bearer boss")
    with pytest.raises(HTTPException):
        auth.require_upload("wrong", None)


def test_an_empty_ingest_key_never_matches(monkeypatch):
    monkeypatch.setattr(config, "INGEST_KEY", "")
    with pytest.raises(HTTPException):
        auth.require_upload("", None)
