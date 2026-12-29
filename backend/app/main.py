import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from .config import ALLOWED_ORIGINS
from .db import engine
from .realtime import KafkaBroadcaster, manager
from .realtime import router as ws_router
from .routes import admin, alerts, forecasts, sensors, simulate

# uvicorn only configures its own loggers; this makes our INFO messages (connects, shutdown) visible too.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("twin.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code before `yield` runs once at startup, code after it once at shutdown.
    broadcaster = KafkaBroadcaster(manager)
    broadcaster.start()       # Kafka thread + 1-second flush task; if Kafka is down the app still starts
    yield
    await broadcaster.stop()  # stops the thread, leaves the consumer group, closes websockets


app = FastAPI(title="Kolkata Digital Twin API", lifespan=lifespan)

# Lets the Vite dev server (a different origin because of the port) call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # FastAPI's default 422 body echoes the rejected value back. For NaN/Infinity that value
    # can't be written as JSON, so building the error response itself crashed (a 500).
    # We return only where the problem is and why, never the raw input.
    errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(OperationalError)
async def database_unavailable(request: Request, exc: OperationalError):
    # OperationalError = the DB can't be reached, dropped the connection, or a query timed out.
    # 503 ("try again later") tells clients it's temporary; without this they'd get a bare 500.
    logger.error("Database error on %s %s: %s", request.method, request.url.path, exc.orig)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable. Try again shortly."},
        headers={"Retry-After": "5"},
    )


# To add a feature later: new file in routes/, include it here.
app.include_router(sensors.router)
app.include_router(forecasts.router)
app.include_router(alerts.router)
app.include_router(simulate.router)
app.include_router(admin.router)
app.include_router(ws_router)


@app.get("/health")
def health():
    # Plain `def` (not `async def`): the DB driver is blocking, and FastAPI runs
    # sync routes in a thread pool so they don't freeze the server.
    with engine.connect() as conn:
        version = conn.execute(text("SELECT PostGIS_Version()")).scalar_one()
    return {"status": "ok", "postgis": version}