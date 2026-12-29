# Kolkata City Twin

**AI Smart City Digital Twin of Kolkata** · B.Tech final-year project, Computer Science and Engineering, Techno India University

A live copy of the city on a screen: it shows air quality at 20 places, forecasts the next 24 hours, raises alerts and lets you try a traffic-signal change safely.

## Problem

Air and traffic data usually sit in separate places, show only the current value, and give no safe way to test a decision. Kolkata needs one view that shows what is happening, what is likely next and what a change might do.

**Objectives:** monitor on one map, ingest readings reliably, forecast 24 hours ahead, flag unusual readings, try signal timings, and keep the design modular.

## What is built

| Part | Status |
|---|---|
| Live map, sensor list, 24-hour chart, alerts | Working |
| Kafka pipeline with dead-letter topic, PostGIS storage | Working |
| Seasonal forecast, forecast alerts, jump / stuck / silent rules | Working |
| Signal timing what-if | Working (not calibrated) |
| LightGBM model trained on real data (`ml/`) | Trained; **not yet shown on the dashboard** |
| Login and roles, spatial outlier rule, vehicle counting, hosting, CI | Not built |

**The dashboard's sensor readings are simulated.** Only the model in `ml/` uses real data.

## Architecture

```
simulator --> Kafka --+--> consumer --> PostGIS <--> jobs (forecast + alerts, every 5 min)
                      |       '--> dead-letter topic      |
                      |                                   v
                      '--> WebSocket -------------> FastAPI --> React dashboard

OpenAQ (real PM2.5) --> ml/train.py --> ml/model.txt --> ml/predict.py --> ml/forecast.json
                                                          (not yet connected to PostGIS)
```

**Stack:** React, Vite, Leaflet, Recharts · FastAPI · Apache Kafka (KRaft) · PostgreSQL 16 + PostGIS · LightGBM · Docker Compose

## Database

| Table | Holds | Linked by |
|---|---|---|
| `sensors` | name, type, location (longitude, latitude) | - |
| `readings` | aqi, pm25, temperature, time | `sensor_id` -> `sensors.id` |
| `forecasts` | made_at, target_time, prediction and band, method | `sensor_id` -> `sensors.id` |
| `alerts` | type, severity, message, status | `sensor_id` -> `sensors.id` (empty = all sensors) |

One reading per sensor per instant, and one open alert per problem.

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

## Forecast model (`ml/`)

Needs Python with `lightgbm`, `pandas` and `numpy`, and a free OpenAQ key in a `.env` file at the project root:

```
OPENAQ_API_KEY=your-key-here
```

```
python ml/download_data.py   # hourly PM2.5 for 7 Kolkata stations, into ml/data/
python ml/train.py           # trains, evaluates, writes model.txt and results.txt
python ml/predict.py         # next 24 hours, into ml/forecast.json
```

Test period from 1 October 2026 (PM2.5, lower is better):

| Method | MAE | RMSE |
|---|---|---|
| Same as now | 15.0 | 25.0 |
| Same hour yesterday | 14.6 | 21.7 |
| Last 24 h average | 15.0 | 21.8 |
| **LightGBM** | **12.1** | **18.3** |

At 1 hour ahead, "same as now" is still better (4.1 against 5.9).

## Tests

| Tests | Run with | Last result |
|---|---|---|
| Backend: rules, forecast, alerts, jobs, API, consumer, simulation | `docker compose run --rm tests` | 148 passed (28 Dec 2026) |
| Frontend | `cd frontend` then `npm test` | 83 passed (28 Dec 2026) |

Failure tests (stopping the consumer or database, sending bad messages) are in [docs/failure-tests.md](docs/failure-tests.md).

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

## Forecast and alerts on the dashboard

- **Forecast (`seasonal_baseline`):** usual AQI of each hour over the last 7 days, newest reading blended into the first 6 hours.
- **Forecast alert:** warning when the predicted peak is above 200, critical above 300.
- **Anomaly alert:** JUMP, STUCK or SILENT, worded "Unusual reading, please check".

To fill the charts on first start:

```
docker compose run --rm simulator python generate_data.py --backfill 48 --sink http --api-url http://api:8000
docker compose exec jobs python -m app.jobs --once
```

Details: [docs/forecast.md](docs/forecast.md).

## What-if simulation

A simplified Webster (1958) model of one junction with two roads. Arrival rates are typed-in assumptions. Every result is an estimate.

```
Invoke-RestMethod -Method Post -Uri http://localhost:8000/simulate -ContentType 'application/json' -Body '{"main_green_s": 45}'
```

Details: [docs/simulation.md](docs/simulation.md).

## Limitations

- Sensor readings are simulated.
- The traffic model is not calibrated against real traffic.
- The model's test period is short (under three months).
- Real data arrives hours late, so a model forecast starts from older readings.
- AQI from hourly PM2.5 is indicative: the official CPCB index uses a 24-hour average.

## Security and privacy

- **No login yet:** anyone who can reach the API can upload readings and acknowledge alerts. Do not expose it publicly.
- The database user and password (`twin`) are for local development only.
- API keys stay in `.env`, which Git ignores.
- **Planned vehicle counting:** store only counts. No faces, number plates or video.

## Login and roles

Visitors can view everything. Operators and admins sign in to acknowledge alerts and run the simulation. Setup: [docs/auth.md](docs/auth.md).

## Data credits

- Air quality data: [OpenAQ](https://openaq.org) and its source providers
- Map data: [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- Map tiles: [CARTO](https://carto.com/attributions)
- AQI categories: Central Pollution Control Board, India
- Temperature for real stations: [Open-Meteo](https://open-meteo.com/) weather-model estimate (CC BY 4.0)

## Project layout

```
backend/     API, consumer, jobs, forecast and alert rules, tests
frontend/    React dashboard and tests
simulator/   sensor simulator and fault injector
ml/          real-data download, training and prediction
db/init/     database schema and sample sensors
docs/        conventions, failure tests, forecast, simulation, limits
```

## Team

Astha Bang, Mariya Arshad, Khusi Tiwari, Uzma Sayeed, Arifa Siddiqui
