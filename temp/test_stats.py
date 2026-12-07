"""Cross-check /api/stats against raw SQL. Temporary; deleted after use."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server

db = sqlite3.connect("hex_population.db")
raw = db.cursor()


def one(sql, *args):
    return raw.execute(sql, args).fetchone()[0]


client = server.app.test_client()
resp = client.get("/api/stats")
data = resp.get_json()

print(f"HTTP {resp.status_code}")
for key, value in data.items():
    print(f"  {key}: {value}")

sums = {r: one("SELECT SUM(population) FROM hexagons WHERE resolution = ?", r)
        for r in (4, 6)}
counts = {r: one("SELECT COUNT(*) FROM hexagons WHERE resolution = ?", r)
          for r in (4, 6)}

basis = max(sums, key=lambda r: (sums[r], r))
expected_max = one("SELECT MAX(population) FROM hexagons WHERE resolution = ?", basis)
expected_min = one("SELECT MIN(population) FROM hexagons WHERE population > 0 AND resolution = ?", basis)

checks = [
    ("total_population is one resolution, not both", data["total_population"] == sums[basis]),
    ("total_population is 8,031,924,024", data["total_population"] == 8_031_924_024),
    ("total_population is not the double count", data["total_population"] != 16_063_848_048),
    ("per-resolution map matches SQL", data["population_by_resolution"] == {str(k): v for k, v in sums.items()}),
    ("reporting_resolution names the basis", data["reporting_resolution"] == basis),
    ("max_population comes from the basis resolution", data["max_population"] == expected_max),
    ("min_population comes from the basis resolution", data["min_population"] == expected_min),
    ("by_resolution counts unchanged", data["by_resolution"] == {str(k): v for k, v in counts.items()}),
    ("total_hexagons unchanged", data["total_hexagons"] == 2_088_254),
    ("index still served", client.get("/").status_code == 200),
]

print()
failed = 0
for name, ok in checks:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    failed += not ok

print()
print("ALL PASS" if failed == 0 else f"{failed} FAILED")
db.close()
raise SystemExit(1 if failed else 0)
