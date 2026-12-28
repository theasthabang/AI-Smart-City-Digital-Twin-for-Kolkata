"""Hourly air temperature from Open-Meteo (no key; data licence CC BY 4.0).
It is a weather-model estimate for the station's location, not a reading from the station."""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone

URL = "https://api.open-meteo.com/v1/forecast"


def parse_hourly(payload: dict) -> dict:
    """{hour (UTC): degrees C}. Missing values are left out."""
    hourly = payload["hourly"]
    return {datetime.fromisoformat(t).replace(tzinfo=timezone.utc): float(v)
            for t, v in zip(hourly["time"], hourly["temperature_2m"]) if v is not None}


def hourly_temperature(lat: float, lng: float) -> dict:
    query = urllib.parse.urlencode({"latitude": lat, "longitude": lng, "hourly": "temperature_2m",
                                    "past_days": 4, "forecast_days": 1, "timezone": "UTC"})
    with urllib.request.urlopen(f"{URL}?{query}", timeout=20) as response:
        return parse_hourly(json.load(response))
