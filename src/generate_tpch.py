"""Task 3: generate TPC-H data with DuckDB, export CSVs for PostgreSQL, save the 22 queries."""
import argparse
import time
from pathlib import Path

import duckdb

TABLES = ["region", "nation", "supplier", "customer", "part", "partsupp", "orders", "lineitem"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sf", type=float, default=1, help="TPC-H scale factor")
    args = parser.parse_args()

    sf_tag = f"sf{args.sf:g}"
    root = Path(__file__).resolve().parents[1]
    csv_dir = root / "data" / sf_tag
    csv_dir.mkdir(parents=True, exist_ok=True)
    db_path = root / "data" / f"tpch_{sf_tag}.duckdb"
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    con.execute("INSTALL tpch; LOAD tpch;")

    t0 = time.perf_counter()
    con.execute(f"CALL dbgen(sf={args.sf})")
    print(f"dbgen sf={args.sf:g}: {time.perf_counter() - t0:.1f} s\n")

    print(f"{'table':<10}{'rows':>12}")
    for t in TABLES:
        n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        out = (csv_dir / f"{t}.csv").as_posix()
        con.execute(f"COPY {t} TO '{out}' (FORMAT csv, HEADER false, DELIMITER '|')")
        print(f"{t:<10}{n:>12,}")

    qdir = root / "sql" / "queries"
    qdir.mkdir(parents=True, exist_ok=True)
    rows = con.execute("SELECT query_nr, query FROM tpch_queries() ORDER BY query_nr").fetchall()
    for nr, q in rows:
        (qdir / f"q{nr:02d}.sql").write_text(q.strip() + "\n", encoding="utf-8")
    print(f"\n{len(rows)} queries saved to {qdir}")

    con.close()


if __name__ == "__main__":
    main()
