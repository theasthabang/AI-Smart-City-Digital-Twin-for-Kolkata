import os

from sqlalchemy import create_engine

# Default matches docker-compose.yml. Override with the DATABASE_URL environment variable.
# "postgresql+psycopg://" = use the psycopg v3 driver (a plain "postgresql://" would look for psycopg2).
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://twin:twin@localhost:5432/twin"
)

# The engine owns a small connection pool. We use it with plain SQL:
#   with engine.connect() as conn:
#       rows = conn.execute(text("SELECT ..."), {"param": value}).mappings().all()
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # quietly replaces dead connections (e.g. after a Docker restart)
    # Run every session in UTC, so timestamps come back as UTC.
    connect_args={"options": "-c timezone=UTC"},
)