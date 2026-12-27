import json
import urllib.parse
import urllib.request
from pathlib import Path

# Read the key from the .env file in the main folder
env = (Path(__file__).parent.parent / ".env").read_text(encoding="utf-8-sig")
key = next(line.split("=", 1)[1].strip() for line in env.splitlines() if line.startswith("OPENAQ_API_KEY="))

params = urllib.parse.urlencode({
    "coordinates": "22.5726,88.3639",  # Kolkata
    "radius": 25000,                   # metres
    "parameters_id": 2,                # PM2.5
    "limit": 100,
})
request = urllib.request.Request(f"https://api.openaq.org/v3/locations?{params}", headers={"X-API-Key": key})
with urllib.request.urlopen(request, timeout=30) as response:
    stations = json.load(response)["results"]

print(f"{len(stations)} PM2.5 stations found\n")
for s in stations:
    first = (s.get("datetimeFirst") or {}).get("utc", "-")[:10]
    last = (s.get("datetimeLast") or {}).get("utc", "-")[:10]
    print(f"{s['id']:>8}  {first} to {last}  {s['name']}")