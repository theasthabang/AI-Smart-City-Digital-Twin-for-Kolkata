# Kolkata City Twin

A live air-quality dashboard for Kolkata. 20 sensors send a reading every few seconds; the readings travel through
Kafka into a PostGIS database, and a React dashboard shows them on a map, in a sensor list and in a chart of the last 24 hours
with a simple forecast of the next 24. A background job raises alerts for predicted high AQI and for unusual readings.
A second tab, **Simulation**, estimates how signal timing at one junction changes waiting times, from assumed traffic.

**The sensor data is simulated** (`simulator/generate_data.py`), not measured. See [docs/known-limits.md](docs/known-limits.md).

## Architecture

```
simulator --publish--> Kafka topic sensor.readings
                          |
                          |-- consumer (group db-writer) ----> PostGIS (sensors, readings) --> API, HTTP ----+
                          |       '-- bad messages ----------> Kafka topic sensor.readings.dlq             |
                          |                                                                                  v
                          '-- API (group ws-broadcaster) --> WebSocket /ws/readings ----------------> React dashboard

jobs (every 5 minutes): reads PostGIS --> writes forecasts and alerts to PostGIS --> API, HTTP --> React dashboard
```

- **simulator**: makes plausible readings for every sensor (daily rush-hour pattern plus noise and random spikes).
- **Kafka** (single node, KRaft): the conveyor belt between the simulator and everything else.
- **consumer**: validates each message and writes it to PostGIS. A bad message goes to the dead-letter topic instead of stopping the stream. A reading that arrives twice is stored once.
- **API** (FastAPI): serves sensors, readings, forecasts and alerts over HTTP, and pushes new readings to browsers over a WebSocket.
- **jobs**: every `JOBS_INTERVAL_S` seconds (default 300) makes a 24-hour forecast for every sensor, raises alerts when the forecast peak is above 200, and checks the readings for jumps, flat lines and silence.
- **dashboard** (React + Vite + Leaflet): live map with the AQI number on every marker, a sensor list you can use with the keyboard, summary cards, a status badge (Live / Reconnecting / Offline) and a 24-hour chart per sensor with the forecast as a dashed line, and an Alerts list where an alert can be acknowledged.

Every message and the `/sensors/latest` response carry the server's clock (`server_time`), so a wrong clock on the viewer's computer does not change which sensors count as stale (no reading for over 2 minutes).

## Run with Docker

You need Docker Desktop. From the project root:

**First run** (builds the images, creates the database, starts everything):

```
docker compose up -d --build
docker compose ps
```

`db`, `kafka` and `api` should become healthy, and `consumer` and `simulator` should be Up. The files in `db/init/` (listed in `docker-compose.yml`) run only the first time, when the database volume is empty.

**Normal run** (later):

```
docker compose up -d
docker compose stop
```

**Logs**:

```
docker compose logs -f simulator
docker compose logs -f consumer
docker compose logs --tail 50 api
```

**Reset** (deletes ALL database and Kafka data, then starts fresh and runs the `db/init/` files again):

```
docker compose down -v
docker compose up -d --build
```

**Dashboard** (not in Docker, runs on your machine):

```
cd frontend
npm install
npm run dev
```

## URLs

| What | URL |
|---|---|
| Dashboard | http://localhost:5173 |
| API | http://localhost:8000 |
| API docs (try the endpoints) | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| Latest reading per sensor | http://localhost:8000/sensors/latest |
| Forecast of sensor 1 | http://localhost:8000/sensors/1/forecast |
| Open alerts | http://localhost:8000/alerts?status=active&status=acknowledged |
| Simulation (POST, see below) | http://localhost:8000/simulate |
| WebSocket | ws://localhost:8000/ws/readings |
| PostGIS (user, password and database are all `twin`; development only) | 127.0.0.1:5432 |
| Kafka (from your machine) | 127.0.0.1:9092 |

## Environment variables

Names only. All have defaults that match `docker-compose.yml`.

| Where | Names |
|---|---|
| Backend (API and consumer) | `DATABASE_URL`, `KAFKA_BOOTSTRAP`, `KAFKA_TOPIC`, `KAFKA_DLQ_TOPIC`, `ALLOWED_ORIGINS` |
| Jobs | `JOBS_INTERVAL_S`, `ANOMALY_JUMP_AQI`, `ANOMALY_JUMP_WINDOW_MINUTES`, `ANOMALY_STUCK_MINUTES`, `ANOMALY_STUCK_MIN_READINGS`, `ANOMALY_SILENT_MINUTES` |
| Simulator | `KAFKA_BOOTSTRAP`, `KAFKA_TOPIC` (or the `--bootstrap` and `--topic` options) |
| Frontend (`frontend/.env`, see `frontend/.env.example`) | `VITE_API_URL`, `VITE_WS_URL`, `VITE_CARTO_KEY` |

## Run the tests

Backend. The database and Kafka must be running (`docker compose up -d`). From `backend/` with the virtual environment active:

```
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

If Windows blocks a compiled package, run the same tests in Docker:

```
docker compose run --rm tests
```

Frontend:

```
cd frontend
npm test
```

## AQI categories

The dashboard uses India's National AQI (CPCB), on a 0 to 500 scale. All colors and wording are in `frontend/src/utils/aqi.js`.

| AQI | Category |
|---|---|
| 0–50 | Good |
| 51–100 | Satisfactory |
| 101–200 | Moderately polluted |
| 201–300 | Poor |
| 301–400 | Very poor |
| 401–500 | Severe |

A value above 500 is shown as "500+" and counted as Severe. A sensor with no reading for over 2 minutes is shown in grey with "--" and a "Stale" label.

## Forecast, alerts and anomaly checks

- **Forecast:** for each sensor, the usual AQI of each hour of the day over the last 7 days, with the newest reading blended in for the first 6 hours, and a band of one standard deviation.
  It is a **baseline** (`seasonal_baseline`), not a trained model, and with simulator data it mostly rediscovers the simulator's own daily pattern. A sensor with less than 6 hours of history gets none.
- **Forecast alerts:** a warning (peak 201 to 300) or critical alert (above 300) when the predicted peak of the next 24 hours is above 200. It is an estimate.
- **Anomaly alerts:** JUMP, STUCK and SILENT checks. They say "Unusual reading, please check". If most sensors are silent, one alert about the pipeline is created instead.
- **Acknowledge:** marks an alert as seen. There is no login yet, so anyone who can reach the API can acknowledge.

To see a forecast right after the first start, load some history (a sensor needs at least 6 hours):

```
docker compose run --rm simulator python generate_data.py --backfill 48 --sink http --api-url http://api:8000
docker compose exec jobs python -m app.jobs --once
```

How it works, how to trigger each anomaly, and the limits: [docs/forecast.md](docs/forecast.md).

## What-if simulation (estimate)

The **Simulation** tab answers: "if the main road gets more or less green at one junction, how do the waits change?"
It is a **simplified textbook model** (Webster, 1958) for one junction with two roads and a fixed cycle. Every result is an **estimate**:
it is **not calibrated against real traffic**, and the arrival rates are **assumptions** you type in or pick from a preset, because the vehicle-counting module is not built.
It needs no database and no new environment variable.

```
Invoke-RestMethod -Method Post -Uri http://localhost:8000/simulate -ContentType 'application/json' -Body '{"main_green_s": 45}'
```

The model, a worked example and its limits: [docs/simulation.md](docs/simulation.md).

## Known limits

The data is simulated, and so are the traffic numbers of the what-if simulation. Camera/YOLO analysis and login are **not built**.
The full list is in [docs/known-limits.md](docs/known-limits.md).

## Project layout

```
backend/     FastAPI app (app/: API, consumer, jobs, forecast and alert rules), tests (tests/), Dockerfile
simulator/   sensor simulator (generate_data.py) and the injector for bad messages and anomalies (inject.py)
frontend/    React dashboard (src/), tests (test/)
db/init/     SQL that runs on the first start of the database
docs/        conventions, failure tests, forecast and alerts, simulation, known limits
```