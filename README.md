# 🏙️ Kolkata City Twin

### AI Smart City Digital Twin of Kolkata

**See what is happening, what is likely next, and what a change might do, before doing it on the road.**

A live view of Kolkata's air quality that streams sensor readings, forecasts the next 24 hours, raises alerts and lets you test a traffic signal change safely.

<!-- After adding screenshots to docs/screenshots/, remove these comment marks.
![Dashboard](docs/screenshots/dashboard.png)
| Sensor details | What-if simulation |
|---|---|
| ![Sensor popup](docs/screenshots/sensor.png) | ![Simulation](docs/screenshots/simulation.png) |
-->

## ✨ Highlights

| | |
|---|---|
| 🗺️ **Live map** | 27 sensors coloured by AQI, updated over WebSocket |
| 🔮 **24-hour forecast** | LightGBM on real station data, about 17% lower error than the best simple baseline |
| 🚨 **Alerts** | High AQI expected, plus jump, stuck, silent and outlier sensor checks |
| 🚦 **Traffic what-if** | Compare signal timings before trying them (Webster's model) |
| 🚗 **Vehicle counting** | YOLOv8 + ByteTrack on a demo video |
| 🔐 **Roles** | Public, operator and admin, with an audit log |
| 🧪 **Reliability** | About 250 automated tests and 5 failure tests |

> **Current status:** 20 of the 27 sensors are simulated and labelled as such, standing in for physical sensors. The other 7 are real OpenAQ stations.

## 🎯 Problem

Air and traffic data usually sit in separate places, show mostly the current value, and give no safe way to test a decision. This project puts monitoring, forecasting, alerting and testing in one place.

## 🌍 Intended real-world use

The goal is to run this system **without the simulator**, on physical sensors placed across Kolkata. The simulator is a stand-in until those sensors exist.

```mermaid
flowchart LR
    S[PM2.5 sensors] -->|MQTT| B[MQTT broker + bridge]
    CAM[Cameras<br/>count on site] -->|counts only| B
    B --> K[(Kafka)]
    K --> P[Existing pipeline<br/>check, store, forecast, alert]
    ST[Official stations] --> P
    P --> OP[Operators:<br/>alerts and what-if]
    P --> PUB[Public:<br/>air quality and advice]
```

| Part | Today | Planned |
|---|---|---|
| Sensors | Simulated, plus 7 real stations | Physical sensors, plus official stations |
| Data input | Simulator writes to Kafka | MQTT, then Kafka |
| Accuracy of cheap sensors | Not applicable | Calibrated against official stations |
| Vehicle counts | One recorded video | Live cameras |
| Alerts | Dashboard | Dashboard, SMS or email |
| Hosting | Laptop | Secured cloud server |

The MQTT bridge, device authentication, calibration, live counting and hosting are **not built yet**.

## 🏗️ Architecture

```mermaid
flowchart LR
    SIM[Simulator<br/>20 sensors] --> K[(Apache Kafka)]
    K --> C[Consumer]
    K --> API[FastAPI]
    C -->|valid| DB[(PostgreSQL + PostGIS)]
    C -->|invalid| DLQ[Dead-letter topic]
    EXT[OpenAQ<br/>Open-Meteo] --> J[Jobs<br/>every 5 min]
    J <--> DB
    API <--> DB
    API <-->|HTTP + WebSocket| UI[React dashboard]
    UI -.sign in.-> AUTH[Supabase Auth]
    API -.verify token.-> AUTH
```

**How a reading travels**

1. The simulator sends a reading to Kafka.
2. The consumer validates it and stores it. A bad message goes to a dead-letter topic.
3. The API also reads it from Kafka and pushes it to the browser.
4. Every 5 minutes, jobs fetch real station data, forecast, check sensors and update alerts.

If the database is down, readings wait in Kafka and are saved later. Repeated messages are ignored by a unique constraint.

## 🧰 Tech stack

| Layer | Tools |
|---|---|
| Frontend | React 19, Vite, Leaflet, Recharts |
| Backend | FastAPI, WebSocket |
| Streaming | Apache Kafka (KRaft) |
| Database | PostgreSQL 16, PostGIS |
| Machine learning | LightGBM, pandas, NumPy, YOLOv8 |
| Auth | Supabase |
| DevOps | Docker Compose, GitHub Actions |

## 📊 Forecast accuracy

PM2.5 mean absolute error in µg/m³ on real stations, lower is better. The data is split by time: the model is tested on a later period than it was trained on.

| Hours ahead | LightGBM | Best simple method |
|---|---|---|
| 1 | 5.9 | **4.1** |
| 6 | **11.1** | 13.6 |
| 12 | **12.9** | 14.6 |
| 24 | **14.3** | 14.7 |
| All | **12.1** | 14.6 |

At 1 hour ahead the simple method is still better. Simulated sensors use a seasonal average, not the model.

## 🚗 Vehicle counting

The model counted **27** vehicles in a 44-second stock video, and a hand count gave **23**, so it over-counted by about 17%. This is a single clip, not a general accuracy figure.

## 🚀 Quick start

**You need:** Docker Desktop and Node.js. Run one line at a time.

```bash
git clone https://github.com/theasthabang/AI-Smart-City-Digital-Twin-for-Kolkata.git
cd AI-Smart-City-Digital-Twin-for-Kolkata
docker compose up -d --build
docker compose ps
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**.

To fill the charts on first start (from the project folder, in a second terminal):

```bash
docker compose run --rm simulator python generate_data.py --backfill 48 --sink http --api-url http://api:8000
docker compose exec jobs python -m app.jobs --once
```

| Task | Command |
|---|---|
| Start | `docker compose up -d` |
| Stop | `docker compose stop` |
| Logs | `docker compose logs -f consumer` |
| Reset (**deletes all data**) | `docker compose down -v` |

Real station data needs a free OpenAQ key in a `.env` file at the project root: `OPENAQ_API_KEY=your-key-here`. Login setup is in [docs/auth.md](docs/auth.md).

### URLs

| What | URL |
|---|---|
| Dashboard | http://localhost:5173 |
| API docs | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| WebSocket | ws://localhost:8000/ws/readings |
| PostgreSQL | 127.0.0.1:5432 (user, password, database `twin`; development only) |
| Kafka | 127.0.0.1:9092 |

### Environment variables

All have working defaults for local use.

| Where | Names |
|---|---|
| Backend | `DATABASE_URL`, `KAFKA_BOOTSTRAP`, `KAFKA_TOPIC`, `KAFKA_DLQ_TOPIC`, `ALLOWED_ORIGINS`, `INGEST_KEY`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` |
| Jobs | `JOBS_INTERVAL_S`, `OPENAQ_API_KEY`, `ANOMALY_*` |
| Frontend (`frontend/.env`) | `VITE_API_URL`, `VITE_WS_URL`, `VITE_CARTO_KEY`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_KEY` |

## 🔌 API

| Endpoint | Purpose | Access |
|---|---|---|
| `GET /sensors/latest` | Newest reading of each sensor | Public |
| `GET /sensors/{id}/history`, `/forecast` | Past and future values | Public |
| `GET /city/trend` | City average AQI over time | Public |
| `GET /alerts` | Alerts | Public |
| `POST /alerts/{id}/acknowledge` | Mark an alert as seen | Operator, admin |
| `POST /simulate` | Signal timing what-if | Operator, admin |
| `POST /readings/bulk` | Upload readings | Ingest key or admin |
| `GET /admin/overview`, `/admin/audit` | Health and audit log | Admin |

## 🗄️ Database

```mermaid
erDiagram
    sensors ||--o{ readings : has
    sensors ||--o{ forecasts : has
    sensors |o--o{ alerts : raises
    sensors { int id PK
              text name
              text type
              point location }
    readings { int sensor_id FK
               real aqi
               real pm25
               real temperature
               timestamptz timestamp }
    forecasts { int sensor_id FK
                timestamptz target_time
                real aqi_pred
                text method }
    alerts { int sensor_id FK
             text type
             text severity
             text status }
    audit_log { text actor_email
                text action
                text target }
```

## 🧪 Testing

| Suite | Run with |
|---|---|
| Backend | `docker compose run --rm tests` |
| Frontend | `cd frontend` then `npm test` |

Both run on every push with GitHub Actions. Failure tests (stopping services, sending bad messages) are in [docs/failure-tests.md](docs/failure-tests.md).

## 🚨 AQI and alert rules

| AQI | 0–50 | 51–100 | 101–200 | 201–300 | 301–400 | 401+ |
|---|---|---|---|---|---|---|
| Category | Good | Satisfactory | Moderately polluted | Poor | Very poor | Severe |

A forecast peak above 200 raises a warning, above 300 a critical alert. Sensor alerts mean "please check", not "broken".

## ⚠️ Limitations

- 20 of the 27 sensors are simulated.
- Real station data can arrive hours late.
- The traffic model is one junction and is not calibrated against real traffic.
- Vehicle counting runs on a recorded video, not a live camera.
- AQI from hourly PM2.5 is indicative: the official index uses a 24-hour average.
- Runs locally. It is not hosted or load tested.

## 🛣️ Roadmap

- [ ] Physical low-cost sensors with MQTT and calibration
- [ ] Weather features in the forecast
- [ ] Field calibration of the traffic model
- [ ] Live camera vehicle counting
- [ ] Online deployment

## 📁 Project layout

```
backend/     API, consumer, jobs, forecast and alert rules, tests
frontend/    React dashboard and tests
simulator/   sensor simulator and fault injector
ml/          data download, training, prediction, vehicle counting notebook
db/init/     database schema and sample sensors
docs/        conventions, failure tests, forecast, simulation, limits
```

## 👩‍💻 Team

**B.Tech Computer Science and Engineering, Techno India University**

Astha Bang · Mariya Arshad · Khusi Tiwari · Uzma Sayeed · Arifa Siddiqui

## 🙏 Credits

[OpenAQ](https://openaq.org) and its source providers · [Open-Meteo](https://open-meteo.com/) (CC BY 4.0) · [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors · [CARTO](https://carto.com/attributions) · AQI categories from the Central Pollution Control Board, India · Demo video from [Pexels](https://www.pexels.com/video/a-city-street-with-cars-and-buses-on-it-18437773/) by Enrique B · [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) (AGPL-3.0)