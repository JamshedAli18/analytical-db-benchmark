"""Task 16: data quality report on the NYC taxi warehouse (DuckDB copy, read-only)."""
import csv
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ("coalesce(fare_amount,0) + coalesce(extra,0) + coalesce(mta_tax,0) + coalesce(tip_amount,0) "
              "+ coalesce(tolls_amount,0) + coalesce(improvement_surcharge,0) + coalesce(congestion_surcharge,0) "
              "+ coalesce(airport_fee,0) + coalesce(cbd_congestion_fee,0)")

# (category, check, WHERE condition on fact_trips f joined to pickup zone z, expectation)
CHECKS = [
    ("completeness", "NULL in any key column",
     "f.pickup_date_key IS NULL OR f.pickup_zone_key IS NULL OR f.dropoff_zone_key IS NULL "
     "OR f.vendor_key IS NULL OR f.rate_code_key IS NULL OR f.payment_type_key IS NULL", "0"),
    ("completeness", "passenger_count NULL", "f.passenger_count IS NULL", "Flex Fare trips only"),
    ("consistency", "passenger_count NULL but not Flex Fare",
     "f.passenger_count IS NULL AND f.payment_type_key <> 0", "~0"),
    ("consistency", "Flex Fare with passenger_count present",
     "f.payment_type_key = 0 AND f.passenger_count IS NOT NULL", "~0"),
    ("consistency", "total_amount != sum of components (> $0.01)",
     f"abs(coalesce(f.total_amount,0) - ({COMPONENTS})) > 0.01", "small"),
    ("validity", "passenger_count = 0", "f.passenger_count = 0", "info"),
    ("validity", "passenger_count > 6", "f.passenger_count > 6", "~0"),
    ("validity", "zero distance (flagged)", "f.is_zero_distance", "flagged, kept"),
    ("validity", "duration < 1 minute", "f.duration_min < 1", "info"),
    ("validity", "duration > 3 hours", "f.duration_min > 180", "small"),
    ("validity", "adjustment: negative fare or total (flagged)", "f.is_adjustment", "flagged, kept"),
    ("validity", "fare_amount > $500", "f.fare_amount > 500", "~0"),
    ("validity", "tip > fare (fare > 0)", "f.fare_amount > 0 AND f.tip_amount > f.fare_amount", "small"),
    ("business rule", "cbd_congestion_fee charged before 5 Jan 2025",
     "f.cbd_congestion_fee > 0 AND f.pickup_datetime < TIMESTAMP '2025-01-05'", "0"),
    ("business rule", "airport_fee on non-JFK/LGA pickups",
     "f.airport_fee > 0 AND z.zone_name NOT IN ('JFK Airport', 'LaGuardia Airport')", "0"),
]


def main():
    con = duckdb.connect(str(ROOT / "data" / "nyc_dw.duckdb"), read_only=True)
    total = con.execute("SELECT count(*) FROM fact_trips").fetchone()[0]
    rows = []

    dup = con.execute("SELECT count(*) - count(DISTINCT trip_id) FROM fact_trips").fetchone()[0]
    rows.append(("uniqueness", "duplicate trip_id", dup, "0"))

    for category, name, cond, expect in CHECKS:
        n = con.execute(f"""
            SELECT count(*) FROM fact_trips f
            JOIN dim_zone z ON f.pickup_zone_key = z.zone_key
            WHERE {cond}""").fetchone()[0]
        rows.append((category, name, n, expect))

    for reason, n in con.execute(
            "SELECT reject_reason, count(*) FROM etl_rejects GROUP BY 1 ORDER BY 2 DESC").fetchall():
        rows.append(("rejected in ETL", reason, n, "removed"))
    con.close()

    print(f"fact_trips rows: {total:,}\n")
    print(f"{'category':<16}{'check':<48}{'rows':>12}{'%':>8}  expectation")
    out_rows = []
    for category, name, n, expect in rows:
        pct = 100 * n / total
        print(f"{category:<16}{name:<48}{n:>12,}{pct:>7.2f}%  {expect}")
        out_rows.append([category, name, n, round(pct, 4), expect])

    out = ROOT / "results" / "dq_nyc.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["category", "check", "rows", "pct_of_fact", "expectation"])
        w.writerows(out_rows)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
