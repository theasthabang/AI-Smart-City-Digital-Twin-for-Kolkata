import csv
from collections import Counter
from pathlib import Path

print(f"{'station':18}" + "".join(f"{y:>7}" for y in range(2023, 2027)) + "   total")
for path in sorted((Path(__file__).parent / "data").glob("*.csv")):
    with path.open() as f:
        per_year = Counter(row["time_utc"][:4] for row in csv.DictReader(f))
    cells = ""
    for year in range(2023, 2027):
        hours = 8784 if year % 4 == 0 else 8760
        cells += f"{100 * per_year[str(year)] / hours:>6.0f}%"
    print(f"{path.stem:18}{cells}{sum(per_year.values()):>8}")