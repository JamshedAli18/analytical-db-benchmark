"""Tasks 4 + 6: load TPC-H CSVs into PostgreSQL, add primary keys, ANALYZE, verify counts vs DuckDB."""
import argparse
import csv
import time
from pathlib import Path

import duckdb
import psycopg
from dotenv import load_dotenv

TABLES = ["region", "nation", "supplier", "customer", "part", "partsupp", "orders", "lineitem"]
PRIMARY_KEYS = {
    "region": "r_regionkey",
    "nation": "n_nationkey",
    "supplier": "s_suppkey",
    "customer": "c_custkey",
    "part": "p_partkey",
    "partsupp": "ps_partkey, ps_suppkey",
    "orders": "o_orderkey",
    "lineitem": "l_orderkey, l_linenumber",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sf", type=float, default=1)
    args = parser.parse_args()
    sf_tag = f"sf{args.sf:g}"

    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    csv_dir = root / "data" / sf_tag
    schema_sql = (root / "sql" / "schema_pg.sql").read_text(encoding="utf-8-sig")

    with psycopg.connect(autocommit=True) as conn:
        conn.execute(schema_sql)
        print("Schema created\n")

        load_times = {}
        for t in TABLES:
            t0 = time.perf_counter()
            with conn.cursor() as cur:
                with cur.copy(f"COPY {t} FROM STDIN (FORMAT csv, DELIMITER '|')") as cp:
                    with open(csv_dir / f"{t}.csv", "rb") as f:
                        while chunk := f.read(1 << 20):
                            cp.write(chunk)
            load_times[t] = time.perf_counter() - t0
            print(f"loaded {t:<10} in {load_times[t]:6.1f} s")

        t0 = time.perf_counter()
        for t, cols in PRIMARY_KEYS.items():
            conn.execute(f"ALTER TABLE {t} ADD PRIMARY KEY ({cols})")
        pk_time = time.perf_counter() - t0
        t0 = time.perf_counter()
        conn.execute("ANALYZE")
        analyze_time = time.perf_counter() - t0
        print(f"\nprimary keys: {pk_time:.1f} s | ANALYZE: {analyze_time:.1f} s\n")

        duck = duckdb.connect(str(root / "data" / f"tpch_{sf_tag}.duckdb"), read_only=True)
        rows = []
        print(f"{'table':<10}{'postgres':>12}{'duckdb':>12}{'match':>7}{'PG MB':>9}")
        for t in TABLES:
            pg_n = conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            dk_n = duck.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            mb = conn.execute("SELECT pg_total_relation_size(%s)", (t,)).fetchone()[0] / 2**20
            ok = pg_n == dk_n
            rows.append([t, pg_n, dk_n, ok, round(load_times[t], 2), round(mb, 1)])
            print(f"{t:<10}{pg_n:>12,}{dk_n:>12,}{'yes' if ok else 'NO':>7}{mb:>9.1f}")
        duck.close()

        total_mb = sum(r[5] for r in rows)
        print(f"\nPostgreSQL total size: {total_mb:.0f} MB")
        print(f"DuckDB file size: {(root / 'data' / f'tpch_{sf_tag}.duckdb').stat().st_size / 2**20:.0f} MB")

    out = root / "results" / f"load_{sf_tag}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["table", "postgres_rows", "duckdb_rows", "match", "pg_load_s", "pg_size_mb"])
        w.writerows(rows)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()

