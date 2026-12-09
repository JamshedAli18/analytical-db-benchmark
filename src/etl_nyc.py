"""Task 15: ETL - NYC yellow taxi Parquet (Jan-Mar 2025) -> star schema in DuckDB and PostgreSQL."""
import argparse
import shutil
import time
from pathlib import Path

import duckdb
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
NYC = (ROOT / "data" / "nyc").as_posix()
DW_FILE = ROOT / "data" / "nyc_dw.duckdb"
CSV_DIR = ROOT / "data" / "nyc_etl"
PG_DB = "nyc_dw"
TABLES = ["dim_date", "dim_zone", "dim_vendor", "dim_rate_code", "dim_payment", "etl_rejects", "fact_trips"]

STAGING_SQL = f"""
CREATE TABLE stg_trips AS
SELECT row_number() OVER () AS trip_id, *
FROM read_parquet('{NYC}/yellow_tripdata_2025-*.parquet');
"""

DIMS_SQL = f"""
CREATE TABLE dim_date AS
SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key,
       CAST(d AS DATE)                        AS full_date,
       CAST(year(d) AS SMALLINT)              AS year,
       CAST(quarter(d) AS SMALLINT)           AS quarter,
       CAST(month(d) AS SMALLINT)             AS month,
       strftime(d, '%B')                      AS month_name,
       CAST(day(d) AS SMALLINT)               AS day_of_month,
       CAST(isodow(d) AS SMALLINT)            AS day_of_week,
       strftime(d, '%A')                      AS day_name,
       isodow(d) IN (6, 7)                    AS is_weekend
FROM generate_series(TIMESTAMP '2025-01-01', TIMESTAMP '2025-03-31', INTERVAL 1 DAY) AS t(d);

CREATE TABLE dim_zone AS
SELECT CAST(LocationID AS INTEGER) AS zone_key, Borough AS borough, Zone AS zone_name, service_zone
FROM read_csv_auto('{NYC}/taxi_zone_lookup.csv');

CREATE TABLE dim_vendor (vendor_key INTEGER, vendor_name VARCHAR);
INSERT INTO dim_vendor VALUES
    (-1, 'Unknown'), (1, 'Creative Mobile Technologies, LLC'), (2, 'Curb Mobility, LLC'),
    (6, 'Myle Technologies Inc'), (7, 'Helix');

CREATE TABLE dim_rate_code (rate_code_key INTEGER, rate_code_name VARCHAR);
INSERT INTO dim_rate_code VALUES
    (1, 'Standard rate'), (2, 'JFK'), (3, 'Newark'), (4, 'Nassau or Westchester'),
    (5, 'Negotiated fare'), (6, 'Group ride'), (99, 'Null/unknown');

CREATE TABLE dim_payment (payment_type_key INTEGER, payment_type_name VARCHAR);
INSERT INTO dim_payment VALUES
    (0, 'Flex Fare trip'), (1, 'Credit card'), (2, 'Cash'), (3, 'No charge'),
    (4, 'Dispute'), (5, 'Unknown'), (6, 'Voided trip');
"""

CHECK_SQL = """
CREATE VIEW stg_checked AS
SELECT *,
    CASE
        WHEN tpep_pickup_datetime < TIMESTAMP '2025-01-01'
          OR tpep_pickup_datetime >= TIMESTAMP '2025-04-01'          THEN 'pickup outside Jan-Mar 2025'
        WHEN tpep_dropoff_datetime < tpep_pickup_datetime            THEN 'dropoff before pickup'
        WHEN tpep_dropoff_datetime - tpep_pickup_datetime > INTERVAL 24 HOUR THEN 'duration over 24 hours'
        WHEN trip_distance > 100                                     THEN 'distance over 100 miles'
    END AS reject_reason
FROM stg_trips;

CREATE TABLE etl_rejects AS
SELECT trip_id, reject_reason,
       tpep_pickup_datetime AS pickup_datetime, tpep_dropoff_datetime AS dropoff_datetime,
       CAST(VendorID AS INTEGER) AS vendor_id,
       CAST(PULocationID AS INTEGER) AS pu_location_id, CAST(DOLocationID AS INTEGER) AS do_location_id,
       trip_distance, total_amount
FROM stg_checked
WHERE reject_reason IS NOT NULL;
"""

FACT_SQL = """
CREATE TABLE fact_trips AS
SELECT
    trip_id,
    CAST(strftime(tpep_pickup_datetime, '%Y%m%d') AS INTEGER)                 AS pickup_date_key,
    CAST(hour(tpep_pickup_datetime) AS SMALLINT)                              AS pickup_hour,
    tpep_pickup_datetime                                                      AS pickup_datetime,
    tpep_dropoff_datetime                                                     AS dropoff_datetime,
    CASE WHEN PULocationID BETWEEN 1 AND 265 THEN PULocationID ELSE 264 END   AS pickup_zone_key,
    CASE WHEN DOLocationID BETWEEN 1 AND 265 THEN DOLocationID ELSE 264 END   AS dropoff_zone_key,
    CASE WHEN VendorID IN (1, 2, 6, 7) THEN VendorID ELSE -1 END              AS vendor_key,
    CASE WHEN RatecodeID IN (1, 2, 3, 4, 5, 6) THEN CAST(RatecodeID AS INTEGER) ELSE 99 END AS rate_code_key,
    CASE WHEN payment_type BETWEEN 0 AND 6 THEN CAST(payment_type AS INTEGER) ELSE 5 END AS payment_type_key,
    CAST(passenger_count AS SMALLINT)                                         AS passenger_count,
    CAST(trip_distance AS DECIMAL(10,2))                                      AS trip_distance,
    CAST(round(epoch(tpep_dropoff_datetime - tpep_pickup_datetime) / 60.0, 2) AS DECIMAL(10,2)) AS duration_min,
    CAST(fare_amount AS DECIMAL(10,2))                                        AS fare_amount,
    CAST(extra AS DECIMAL(10,2))                                              AS extra,
    CAST(mta_tax AS DECIMAL(10,2))                                            AS mta_tax,
    CAST(tip_amount AS DECIMAL(10,2))                                         AS tip_amount,
    CAST(tolls_amount AS DECIMAL(10,2))                                       AS tolls_amount,
    CAST(improvement_surcharge AS DECIMAL(10,2))                              AS improvement_surcharge,
    CAST(congestion_surcharge AS DECIMAL(10,2))                               AS congestion_surcharge,
    CAST(Airport_fee AS DECIMAL(10,2))                                        AS airport_fee,
    CAST(cbd_congestion_fee AS DECIMAL(10,2))                                 AS cbd_congestion_fee,
    CAST(total_amount AS DECIMAL(10,2))                                       AS total_amount,
    COALESCE(fare_amount < 0 OR total_amount < 0, false)                      AS is_adjustment,
    COALESCE(trip_distance <= 0, false)                                       AS is_zero_distance
FROM stg_checked
WHERE reject_reason IS NULL;
"""

REMAP_SQL = """
SELECT
    count(*) FILTER (WHERE VendorID IS NULL OR VendorID NOT IN (1, 2, 6, 7))                 AS vendor_to_unknown,
    count(*) FILTER (WHERE RatecodeID IS NULL OR RatecodeID NOT IN (1, 2, 3, 4, 5, 6, 99))   AS ratecode_to_99,
    count(*) FILTER (WHERE payment_type IS NULL OR payment_type NOT BETWEEN 0 AND 6)          AS payment_to_unknown,
    count(*) FILTER (WHERE PULocationID NOT BETWEEN 1 AND 265 OR DOLocationID NOT BETWEEN 1 AND 265) AS zone_to_264
FROM stg_checked
WHERE reject_reason IS NULL;
"""

PG_KEYS = [
    "ALTER TABLE fact_trips ADD PRIMARY KEY (trip_id)",
    "ALTER TABLE fact_trips ADD CONSTRAINT fk_date FOREIGN KEY (pickup_date_key) REFERENCES dim_date",
    "ALTER TABLE fact_trips ADD CONSTRAINT fk_pu_zone FOREIGN KEY (pickup_zone_key) REFERENCES dim_zone",
    "ALTER TABLE fact_trips ADD CONSTRAINT fk_do_zone FOREIGN KEY (dropoff_zone_key) REFERENCES dim_zone",
    "ALTER TABLE fact_trips ADD CONSTRAINT fk_vendor FOREIGN KEY (vendor_key) REFERENCES dim_vendor",
    "ALTER TABLE fact_trips ADD CONSTRAINT fk_rate FOREIGN KEY (rate_code_key) REFERENCES dim_rate_code",
    "ALTER TABLE fact_trips ADD CONSTRAINT fk_payment FOREIGN KEY (payment_type_key) REFERENCES dim_payment",
    "CREATE INDEX idx_fact_date ON fact_trips (pickup_date_key)",
    "CREATE INDEX idx_fact_pu_zone ON fact_trips (pickup_zone_key)",
    "CREATE INDEX idx_fact_do_zone ON fact_trips (dropoff_zone_key)",
    "ANALYZE",
]


def timed(label, fn):
    t0 = time.perf_counter()
    result = fn()
    print(f"  {label:<52}{time.perf_counter() - t0:7.1f} s")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-csv", action="store_true")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    t_all = time.perf_counter()

    # ---------------- DuckDB warehouse ----------------
    print("DuckDB warehouse")
    if DW_FILE.exists():
        DW_FILE.unlink()
    con = duckdb.connect(str(DW_FILE))
    timed("staging: Parquet -> stg_trips", lambda: con.execute(STAGING_SQL))
    raw_rows = con.execute("SELECT count(*) FROM stg_trips").fetchone()[0]
    timed("dimensions", lambda: con.execute(DIMS_SQL))
    timed("checks + etl_rejects", lambda: con.execute(CHECK_SQL))
    timed("fact_trips", lambda: con.execute(FACT_SQL))
    remap = con.execute(REMAP_SQL).fetchone()
    rejects_by_reason = con.execute(
        "SELECT reject_reason, count(*) FROM etl_rejects GROUP BY 1 ORDER BY 2 DESC").fetchall()
    con.execute("DROP VIEW stg_checked; DROP TABLE stg_trips; CHECKPOINT;")

    duck_counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
    duck_total = con.execute("SELECT sum(total_amount) FROM fact_trips").fetchone()[0]

    CSV_DIR.mkdir(parents=True, exist_ok=True)

    def export():
        for t in TABLES:
            out = (CSV_DIR / f"{t}.csv").as_posix()
            con.execute(f"COPY {t} TO '{out}' (FORMAT csv, HEADER false)")

    timed("export CSVs for PostgreSQL", export)
    con.close()

    # ---------------- PostgreSQL warehouse ----------------
    print("\nPostgreSQL warehouse (nyc_dw)")
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (PG_DB,)).fetchone():
            admin.execute(f"CREATE DATABASE {PG_DB}")

    with psycopg.connect(dbname=PG_DB, autocommit=True) as pg:
        pg.execute((ROOT / "sql" / "dw_schema_pg.sql").read_text(encoding="utf-8-sig"))

        def copy_table(t):
            with pg.cursor() as cur:
                with cur.copy(f"COPY {t} FROM STDIN (FORMAT csv)") as cp:
                    with open(CSV_DIR / f"{t}.csv", "rb") as f:
                        while chunk := f.read(1 << 20):
                            cp.write(chunk)

        timed("load dimensions + rejects",
              lambda: [copy_table(t) for t in TABLES if t != "fact_trips"])
        timed("load fact_trips (COPY)", lambda: copy_table("fact_trips"))
        timed("primary key + 6 foreign keys + 3 indexes + ANALYZE",
              lambda: [pg.execute(s) for s in PG_KEYS])

        pg_counts = {t: pg.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
        pg_total = pg.execute("SELECT sum(total_amount) FROM fact_trips").fetchone()[0]
        pg_db_mb = pg.execute("SELECT pg_database_size(%s)", (PG_DB,)).fetchone()[0] / 2**20
        pg_fact_mb = pg.execute("SELECT pg_total_relation_size('fact_trips')").fetchone()[0] / 2**20

    if not args.keep_csv:
        shutil.rmtree(CSV_DIR)

    # ---------------- Reconciliation ----------------
    print("\nRejected rows by reason")
    for reason, n in rejects_by_reason:
        print(f"  {reason:<32}{n:>10,}")
    print("\nCodes mapped to 'unknown' members (kept in fact)")
    for label, n in zip(["vendor -> -1", "rate code -> 99", "payment -> 5", "zone -> 264"], remap):
        print(f"  {label:<32}{n:>10,}")

    print(f"\n{'table':<16}{'duckdb':>12}{'postgres':>12}  match")
    for t in TABLES:
        print(f"{t:<16}{duck_counts[t]:>12,}{pg_counts[t]:>12,}  {duck_counts[t] == pg_counts[t]}")

    fact, rej = duck_counts["fact_trips"], duck_counts["etl_rejects"]
    print(f"\nraw rows {raw_rows:,} = fact {fact:,} + rejects {rej:,} -> {raw_rows == fact + rej}")
    print(f"sum(total_amount): duckdb {duck_total:,.2f} | postgres {pg_total:,.2f} -> {duck_total == pg_total}")
    print(f"\nstorage: DuckDB file {DW_FILE.stat().st_size / 2**20:,.0f} MB | "
          f"PostgreSQL nyc_dw {pg_db_mb:,.0f} MB (fact_trips incl. indexes {pg_fact_mb:,.0f} MB)")
    print(f"total ETL time {time.perf_counter() - t_all:.0f} s")


if __name__ == "__main__":
    main()
