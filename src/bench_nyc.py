"""Task 17: run the 5 business queries on the NYC warehouse in PostgreSQL and DuckDB."""
import csv
import statistics
import time
from pathlib import Path

import duckdb
import psycopg
from dotenv import load_dotenv

from benchmark import result_hash

ROOT = Path(__file__).resolve().parents[1]
RUNS = 3


def main():
    load_dotenv(ROOT / ".env")
    qfiles = sorted((ROOT / "sql" / "nyc_queries").glob("b*.sql"))
    ans_dir = ROOT / "results" / "answers"
    ans_dir.mkdir(parents=True, exist_ok=True)

    pg = psycopg.connect(dbname="nyc_dw", autocommit=True)
    pg.execute("SET statement_timeout = '120s'")
    duck = duckdb.connect(str(ROOT / "data" / "nyc_dw.duckdb"), read_only=True)

    def run(engine, sql):
        t0 = time.perf_counter()
        if engine == "postgres":
            cur = pg.execute(sql)
            rows = cur.fetchall()
            cols = [d.name for d in cur.description]
        else:
            res = duck.execute(sql)
            rows = res.fetchall()
            cols = [d[0] for d in res.description]
        return time.perf_counter() - t0, rows, cols

    summary = []
    for qf in qfiles:
        sql = qf.read_text(encoding="utf-8-sig")
        title = sql.splitlines()[0].lstrip("- ").strip()
        res = {}
        for engine in ("postgres", "duckdb"):
            _, rows, cols = run(engine, sql)  # warm-up
            times = [run(engine, sql)[0] for _ in range(RUNS)]
            res[engine] = (statistics.median(times), rows, cols, result_hash(rows))

        pg_s, dk_s = res["postgres"][0], res["duckdb"][0]
        match = res["postgres"][3] == res["duckdb"][3]
        _, rows, cols, _ = res["duckdb"]
        summary.append([qf.stem, title, round(pg_s, 4), round(dk_s, 4), round(pg_s / dk_s, 1), match, len(rows)])

        with open(ans_dir / f"{qf.stem}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)

        print(f"\n=== {qf.stem}: {title} ===")
        print(f"  postgres {pg_s:.3f} s | duckdb {dk_s:.3f} s | {pg_s / dk_s:.1f}x | results match: {match}")
        print("  " + " | ".join(cols))
        for r in rows[:12]:
            print("  " + " | ".join(str(v) for v in r))
        if len(rows) > 12:
            print(f"  ... {len(rows)} rows in total, see results/answers/{qf.stem}.csv")

    pg.close()
    duck.close()

    out = ROOT / "results" / "summary_nyc.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query", "title", "pg_median_s", "duck_median_s", "speedup", "results_match", "rows"])
        w.writerows(summary)

    print(f"\n{'query':<6}{'postgres_s':>12}{'duckdb_s':>10}{'speedup':>9}  match")
    for q, _, p, d, s, m, _ in summary:
        print(f"{q:<6}{p:>12.3f}{d:>10.3f}{s:>8.1f}x  {m}")
    print(f"\nSaved {out} and results/answers/")


if __name__ == "__main__":
    main()
