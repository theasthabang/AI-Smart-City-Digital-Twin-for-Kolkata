import json
import urllib.request
from pathlib import Path

env = (Path(__file__).parent.parent / ".env").read_text(encoding="utf-8-sig")
key = next(l.split("=", 1)[1].strip() for l in env.splitlines() if l.startswith("OPENAQ_API_KEY="))

request = urllib.request.Request("https://api.openaq.org/v3/locations/6950/sensors",  # Jadavpur
                                 headers={"X-API-Key": key})
with urllib.request.urlopen(request, timeout=60) as response:
    for s in json.load(response)["results"]:
        first = (s.get("datetimeFirst") or {}).get("utc", "-")[:10]
        last = (s.get("datetimeLast") or {}).get("utc", "-")[:10]
        print(s["id"], s["parameter"]["name"], s["parameter"]["units"], first, "to", last)