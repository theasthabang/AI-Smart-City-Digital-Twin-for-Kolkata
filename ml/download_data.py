import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
env = (ROOT / ".env").read_text(encoding="utf-8-sig")
KEY = next(l.split("=", 1)[1].strip() for l in env.splitlines() if l.startswith("OPENAQ_API_KEY="))
OUT = ROOT / "ml" / "data"
OUT.mkdir(exist_ok=True)

STATIONS = {5614: "padmapukur", 6950: "jadavpur", 6981: "fort_william", 10633: "victoria",
            10851: "bidhannagar", 10904: "rabindra_sarobar", 10918: "ballygunge"}
START = datetime(2023, 1, 1, tzinfo=timezone.utc)


def get(path, **params):
    url = f"https://api.openaq.org/v3/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"X-API-Key": KEY})
    for attempt in range(1, 6):
        time.sleep(1.2)  # stay under the rate limit
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)["results"]
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise
            print(f"  server said {e.code}, waiting...")
        except (urllib.error.URLError, TimeoutError):
            print("  network problem, waiting...")
        time.sleep(15 * attempt)
    raise SystemExit("Gave up. Run the script again: finished stations are skipped.")


now = datetime.now(timezone.utc)
for location_id, name in STATIONS.items():
    target = OUT / f"{name}.csv"
    if target.exists():
        print(f"{name}: already downloaded")
        continue
    print(f"{name}: downloading")
    values = {}
    sensors = [s for s in get(f"locations/{location_id}/sensors") if s["parameter"]["name"] == "pm25"]
    for sensor in sensors:
        for year in range(START.year, now.year + 1):
            page = 1
            while True:
                rows = get(f"sensors/{sensor['id']}/hours",
                           datetime_from=f"{year}-01-01T00:00:00Z",
                           datetime_to=f"{year + 1}-01-01T00:00:00Z",
                           limit=1000, page=page)
                for row in rows:
                    value = row["value"]
                    if value is not None and 0 <= value <= 1000:
                        values[row["period"]["datetimeFrom"]["utc"]] = value
                if len(rows) < 1000:
                    break
                page += 1
    with target.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_utc", "pm25"])
        writer.writerows(sorted(values.items()))
    expected = (now - START).total_seconds() / 3600
    print(f"  {len(values)} hours, {100 * len(values) / expected:.0f}% complete")