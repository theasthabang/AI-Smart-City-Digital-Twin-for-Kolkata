# Forecast, alerts and anomaly checks

The job (`python -m app.jobs`) runs every 5 minutes.

## Forecast (`seasonal_baseline`)
- Usual AQI of each hour of the day over the last 7 days.
- The newest reading (at most 30 minutes old) is blended into the first 6 hours.
- Band: one standard deviation. A sensor with less than 6 hours of history gets no forecast.
- Forecasts older than `FORECAST_RETENTION_HOURS` (default 48) are deleted.

## Alerts
- Forecast: warning when the predicted peak is above 200, critical above 300. Resolves after 3 runs at 200 or less.
- Anomaly: JUMP, STUCK, SILENT ("please check"). Resolves when the rule no longer finds the problem.

## Demo
    docker compose run --rm simulator python generate_data.py --backfill 48 --sink http --api-url http://api:8000
    docker compose exec jobs python -m app.jobs --once

To trigger each anomaly, see the options described at the top of `simulator/inject.py`.

## Spatial outlier rule

Each simulated sensor is compared with the median of the sensors within 5 km (PostGIS `ST_DWithin`), when at least 3 of them are reporting. A difference of more than 150 AQI raises a "please check" alert. It can also be a real local event, such as a fire. Settings: `ANOMALY_OUTLIER_AQI`, `ANOMALY_OUTLIER_RADIUS_M`, `ANOMALY_OUTLIER_MIN_NEIGHBOURS`.

Demo: stop the simulator, then run `python inject.py outlier --sensor-id 2` in the `simulator` folder.
