"""The API server's own clock. The dashboard uses it so a wrong clock on the viewer's computer does not decide what is "stale"."""
from datetime import datetime, timezone


def server_time() -> str:
    """Now as a UTC ISO 8601 string, for example 2026-10-10T07:15:30.123456+00:00."""
    return datetime.now(timezone.utc).isoformat()