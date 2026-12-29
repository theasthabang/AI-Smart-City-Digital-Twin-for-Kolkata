"""The audit log: one row for every change made by a signed-in person. Table: db/init/zz_forecasts_alerts.sql."""
import json

from sqlalchemy import text


def record(conn, user: dict, action: str, target: str, details: dict | None = None) -> None:
    """Call inside the same transaction as the change, so both are saved or neither is."""
    conn.execute(
        text("INSERT INTO audit_log (actor_email, actor_role, action, target, details) "
             "VALUES (:email, :role, :action, :target, CAST(:details AS jsonb))"),
        {"email": user.get("email"), "role": user["role"], "action": action, "target": target,
         "details": json.dumps(details or {})},
    )
