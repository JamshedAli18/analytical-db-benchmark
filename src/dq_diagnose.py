"""Task 16b: diagnose the three DQ findings that need an explanation."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
con = duckdb.connect(str(ROOT / "data" / "nyc_dw.duckdb"), read_only=True)

COMP = ("coalesce(fare_amount,0) + coalesce(extra,0) + coalesce(mta_tax,0) + coalesce(tip_amount,0) "
        "+ coalesce(tolls_amount,0) + coalesce(improvement_surcharge,0) + coalesce(congestion_surcharge,0) "
        "+ coalesce(airport_fee,0) + coalesce(cbd_congestion_fee,0)")


def show(title, sql):
    print(f"\n=== {title} ===")
    res = con.execute(sql)
    cols = [d[0] for d in res.description]
    print("  " + " | ".join(cols))
    for row in res.fetchall():
        print("  " + " | ".join(str(v) for v in row))


show("1a. Most common (total - components) differences", f"""
    SELECT round(total_amount - ({COMP}), 2) AS diff, count(*) AS trips
    FROM fact_trips
    WHERE abs(coalesce(total_amount,0) - ({COMP})) > 0.01
    GROUP BY 1 ORDER BY 2 DESC LIMIT 10""")

show("1b. Mismatch by payment type", f"""
    SELECT p.payment_type_name,
           count(*) AS trips,
           count(*) FILTER (WHERE abs(coalesce(f.total_amount,0) - ({COMP})) > 0.01) AS mismatched,
           round(100.0 * count(*) FILTER (WHERE abs(coalesce(f.total_amount,0) - ({COMP})) > 0.01) / count(*), 1) AS pct
    FROM fact_trips f JOIN dim_payment p USING (payment_type_key)
    GROUP BY 1 ORDER BY 2 DESC""")

show("1c. Mismatch by month", f"""
    SELECT d.month_name,
           round(100.0 * count(*) FILTER (WHERE abs(coalesce(f.total_amount,0) - ({COMP})) > 0.01) / count(*), 1) AS pct
    FROM fact_trips f JOIN dim_date d ON f.pickup_date_key = d.date_key
    GROUP BY d.month, 1 ORDER BY d.month""")

show("2. cbd_congestion_fee before 5 Jan 2025 - by pickup date", """
    SELECT CAST(pickup_datetime AS DATE) AS pickup_date, count(*) AS trips,
           min(pickup_datetime) AS first_pickup, max(pickup_datetime) AS last_pickup,
           min(cbd_congestion_fee) AS min_fee, max(cbd_congestion_fee) AS max_fee
    FROM fact_trips
    WHERE cbd_congestion_fee > 0 AND pickup_datetime < TIMESTAMP '2025-01-05'
    GROUP BY 1 ORDER BY 1""")

show("3. airport_fee on non-JFK/LGA pickups - top pickup zones", """
    SELECT z.zone_key, z.borough, z.zone_name, count(*) AS trips,
           round(avg(f.airport_fee), 2) AS avg_fee
    FROM fact_trips f JOIN dim_zone z ON f.pickup_zone_key = z.zone_key
    WHERE f.airport_fee > 0 AND z.zone_name NOT IN ('JFK Airport', 'LaGuardia Airport')
    GROUP BY 1, 2, 3 ORDER BY 4 DESC LIMIT 10""")

con.close()
