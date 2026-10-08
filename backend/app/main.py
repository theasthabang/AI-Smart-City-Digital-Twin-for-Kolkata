from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .db import engine
from .routes import sensors

app = FastAPI(title="Kolkata Digital Twin API")

# Lets the Vite dev server (a different origin because of the port) call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# To add a feature later (forecasts, YOLO, ...): new file in routes/, include it here.
app.include_router(sensors.router)


@app.get("/health")
def health():
    # Plain `def` (not `async def`): the DB driver is blocking, and FastAPI runs
    # sync routes in a thread pool so they don't freeze the server.
    with engine.connect() as conn:
        version = conn.execute(text("SELECT PostGIS_Version()")).scalar_one()
    return {"status": "ok", "postgis": version}