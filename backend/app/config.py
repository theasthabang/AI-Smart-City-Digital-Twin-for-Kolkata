"""Settings read from environment variables, with defaults that match docker-compose.yml.
Used by main.py (CORS), realtime.py (WebSocket) and jobs.py (forecast, alerts, anomaly rules)."""
import os

# Browser origins allowed to call the API and open the WebSocket. Comma-separated.
# The Vite dev server runs on http://localhost:5173 (vite.config.js uses strictPort).
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]

# ---- Login (Supabase). Both values are public by design; the secret key is never needed here. ----
SUPABASE_URL = (os.getenv("SUPABASE_URL") or "https://rhejwaczfknpketburnq.supabase.co").rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY") or "sb_publishable_vOixaViIAfa0eNbHszqoMQ_Uj-62Bl1"
INGEST_KEY = os.getenv("INGEST_KEY", "")  # secret for programs that upload readings; empty = admins only

# Same names and defaults that consumer.py already uses.
KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "sensor.readings")

# ---- Background jobs (python -m app.jobs) ----
JOBS_INTERVAL_S = float(os.getenv("JOBS_INTERVAL_S", "300"))  # how often the forecast and the rules run

# Anomaly rules. An alert says "please check", never "the sensor is broken": these are only simple checks.
ANOMALY_JUMP_AQI = float(os.getenv("ANOMALY_JUMP_AQI", "150"))                     # JUMP: AQI changes by more than this between two readings in a row
ANOMALY_JUMP_WINDOW_MINUTES = float(os.getenv("ANOMALY_JUMP_WINDOW_MINUTES", "10"))  # ...and that happened within this many minutes
ANOMALY_STUCK_MINUTES = float(os.getenv("ANOMALY_STUCK_MINUTES", "30"))            # STUCK: the very same AQI in every reading of this many minutes
ANOMALY_STUCK_MIN_READINGS = int(os.getenv("ANOMALY_STUCK_MIN_READINGS", "4"))     # ...with at least this many readings
ANOMALY_OUTLIER_AQI = float(os.getenv("ANOMALY_OUTLIER_AQI", "150"))             # OUTLIER: differs from the median of nearby sensors by more than this
ANOMALY_OUTLIER_RADIUS_M = float(os.getenv("ANOMALY_OUTLIER_RADIUS_M", "5000"))    # ..."nearby" = within this many metres
ANOMALY_OUTLIER_MIN_NEIGHBOURS = int(os.getenv("ANOMALY_OUTLIER_MIN_NEIGHBOURS", "3"))  # ...with at least this many neighbours
ANOMALY_SILENT_MINUTES = float(os.getenv("ANOMALY_SILENT_MINUTES", "5"))           # SILENT: no reading for more than this many minutess
FORECAST_RETENTION_HOURS = float(os.getenv("FORECAST_RETENTION_HOURS", "48"))  # older forecasts are deleted by each run
