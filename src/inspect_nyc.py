"""Task 13: inspect the NYC yellow taxi data (Jan-Mar 2025) before designing the warehouse."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
NYC = (ROOT / "data" / "nyc").as_posix()
TRIPS = f"read_parquet('{NYC}/yellow_tripdata_2025-*.parquet')"

con = duckdb.connect()

print("=== Columns ===")
for name, dtype, *_ in con.execute(f"DESCRIBE SELECT * FROM {TRIPS}").fetchall():
    print(f"  {name:<24}{dtype}")

print("\n=== Rows per file ===")
rows = con.execute(f"""
    SELECT regexp_extract(filename, '\\d{{4}}-\\d{{2}}') AS month, count(*) AS trips
    FROM read_parquet('{NYC}/yellow_tripdata_2025-*.parquet', filename = true)
    GROUP BY 1 ORDER BY 1""").fetchall()
for month, n in rows:
    print(f"  {month}  {n:>12,}")
print(f"  total    {sum(n for _, n in rows):>12,}")

print("\n=== Pickup date range ===")
lo, hi = con.execute(f"SELECT min(tpep_pickup_datetime), max(tpep_pickup_datetime) FROM {TRIPS}").fetchone()
print(f"  {lo}  ->  {hi}")

print("\n=== Possible data problems ===")
checks = {
    "pickup outside Jan-Mar 2025": "tpep_pickup_datetime < '2025-01-01' OR tpep_pickup_datetime >= '2025-04-01'",
    "dropoff before pickup": "tpep_dropoff_datetime < tpep_pickup_datetime",
    "trip_distance <= 0": "trip_distance <= 0",
    "trip_distance > 100 miles": "trip_distance > 100",
    "fare_amount < 0": "fare_amount < 0",
    "total_amount < 0": "total_amount < 0",
    "passenger_count NULL": "passenger_count IS NULL",
    "passenger_count = 0": "passenger_count = 0",
    "payment_type NULL or 0": "payment_type IS NULL OR payment_type = 0",
    "unknown zone (264/265)": "PULocationID IN (264, 265) OR DOLocationID IN (264, 265)",
}
total = con.execute(f"SELECT count(*) FROM {TRIPS}").fetchone()[0]
for label, cond in checks.items():
    n = con.execute(f"SELECT count(*) FROM {TRIPS} WHERE {cond}").fetchone()[0]
    print(f"  {label:<30}{n:>12,}  ({100 * n / total:5.2f}%)")

print("\n=== Zone lookup ===")
z = con.execute(f"SELECT count(*), count(DISTINCT Borough) FROM read_csv_auto('{NYC}/taxi_zone_lookup.csv')").fetchone()
print(f"  zones: {z[0]}, boroughs: {z[1]}")
for row in con.execute(f"SELECT * FROM read_csv_auto('{NYC}/taxi_zone_lookup.csv') LIMIT 3").fetchall():
    print("  ", row)
