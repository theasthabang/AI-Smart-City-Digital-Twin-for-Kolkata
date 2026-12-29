"""The admin routes and the audit log."""
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import auth
from app.audit import record
from app.main import app

client = TestClient(app, raise_server_exceptions=False)


def signed_in(monkeypatch, role):
    monkeypatch.setitem(app.dependency_overrides, auth.current_user, lambda: {"email": "boss@test", "role": role})


def test_only_an_admin_may_read_the_admin_routes(monkeypatch):
    assert client.get("/admin/audit").status_code == 401
    for role in ("public", "operator"):
        signed_in(monkeypatch, role)
        assert client.get("/admin/audit").status_code == 403
        assert client.get("/admin/overview").status_code == 403


def test_acknowledging_is_logged_once(engine, monkeypatch):
    with engine.begin() as conn:
        alert_id = conn.execute(text(
            "INSERT INTO alerts (type, severity, message, dedupe_key) VALUES ('anomaly', 'warning', 'audit test', 'test:audit') RETURNING id"
        )).scalar_one()
    try:
        signed_in(monkeypatch, "admin")
        app.dependency_overrides.pop(auth.require_staff, None)  # use the real rule with the admin above
        assert client.post(f"/alerts/{alert_id}/acknowledge").status_code == 200
        assert client.post(f"/alerts/{alert_id}/acknowledge").status_code == 200  # nothing changes the second time
        entries = client.get("/admin/audit").json()["entries"]
        mine = [e for e in entries if e["target"] == f"alert {alert_id}" and e["actor_email"] == "boss@test"]
        assert [(e["action"], e["actor_role"]) for e in mine] == [("alert.acknowledge", "admin")]
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM alerts WHERE id = :id"), {"id": alert_id})


def test_a_failed_change_leaves_no_log_row(engine):
    try:
        with engine.begin() as conn:
            record(conn, {"email": "boss@test", "role": "admin"}, "test.rollback", "nothing")
            raise RuntimeError("the change failed")
    except RuntimeError:
        pass
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'test.rollback'")).scalar_one() == 0


def test_overview_counts_the_sensors(engine, monkeypatch):
    signed_in(monkeypatch, "admin")
    body = client.get("/admin/overview").json()
    assert body["sensors"] >= body["sensors_reporting"] >= 0
    assert body["active_alerts"] >= 0
