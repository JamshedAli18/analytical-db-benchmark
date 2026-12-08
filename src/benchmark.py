"""Task 7: run the 22 TPC-H queries on PostgreSQL and DuckDB, time them, check results match."""
import argparse
import csv
import datetime
import decimal
import hashlib
import statistics
import time
from pathlib import Path

import duckdb
import psycopg
from dotenv import load_dotenv


def result_hash(rows):
    """Order-independent fingerprint of a result; numbers rounded to 2 decimals."""
    lines = []
    for r in rows:
        vals = []
        for v in r:
            if isinstance(v, (float, decimal.Decimal)):
                vals.append(str(int(float(v))) if float(v).is_integer() else f"{float(v):.2f}")
            elif isinstance(v, (datetime.date, datetime.datetime)):
                vals.append(v.isoformat())
            else:
                vals.append(str(v).strip())
        lines.append("|".join(vals))
    lines.sort()
    return hashlib.md5("\n".join(lines).encode()).hexdigest()[:12]


def parse_queries(spec):
    nums = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            nums.update(range(int(a), int(b) + 1))
        else:
            nums.add(int(part))
    return sorted(nums)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sf", type=float, default=1)
    p.add_argument("--engines", default="postgres,duckdb")
    p.add_argument("--queries", default="1-22")
    p.add_argument("--runs", type=int, default=5, help="timed runs after 1 warm-up")
    p.add_argument("--timeout", type=int, default=300, help="seconds per query")
    p.add_argument("--tag", default="baseline")
    p.add_argument("--duckdb-threads", type=int, default=0, help="0 = DuckDB default")
    args = p.parse_args()

    sf_tag = f"sf{args.sf:g}"
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    engines = [e.strip() for e in args.engines.split(",")]
    qnums = parse_queries(args.queries)
    results_dir = root / "results"
    results_dir.mkdir(exist_ok=True)

    pg = duck = None
    env_lines = [f"tag={args.tag}", f"sf={args.sf:g}", f"runs={args.runs}", f"timeout_s={args.timeout}",
                 f"date={datetime.datetime.now().isoformat(timespec='seconds')}"]
    if "postgres" in engines:
        pg = psycopg.connect(autocommit=True)
        pg.execute(f"SET statement_timeout = '{args.timeout}s'")
        for s in ["server_version", "shared_buffers", "work_mem", "effective_cache_size",
                  "max_parallel_workers_per_gather", "jit"]:
            env_lines.append(f"postgres.{s}={pg.execute(f'SHOW {s}').fetchone()[0]}")
    if "duckdb" in engines:
        duck = duckdb.connect(str(root / "data" / f"tpch_{sf_tag}.duckdb"), read_only=True)
        if args.duckdb_threads > 0:
            duck.execute(f"SET threads = {args.duckdb_threads}")
        env_lines.append(f"duckdb.version={duckdb.__version__}")
        for s in ["threads", "memory_limit"]:
            env_lines.append(f"duckdb.{s}={duck.execute(f'SELECT current_setting(\'{s}\')').fetchone()[0]}")
    (results_dir / f"env_{args.tag}_{sf_tag}.txt").write_text("\n".join(env_lines) + "\n", encoding="utf-8")
    print("\n".join(env_lines), "\n")

    def run(engine, sql):
        t0 = time.perf_counter()
        if engine == "postgres":
            rows = pg.execute(sql).fetchall()
        else:
            rows = duck.execute(sql).fetchall()
        return time.perf_counter() - t0, rows

    per_run, summary = [], {}
    for n in qnums:
        sql = (root / "sql" / "queries" / f"q{n:02d}.sql").read_text(encoding="utf-8-sig")
        for engine in engines:
            status, times, nrows, h = "ok", [], None, None
            try:
                _, rows = run(engine, sql)  # warm-up
                nrows, h = len(rows), result_hash(rows)
                for i in range(args.runs):
                    dt, _ = run(engine, sql)
                    times.append(dt)
                    per_run.append([args.tag, sf_tag, f"q{n:02d}", engine, i + 1, round(dt, 4)])
            except psycopg.errors.QueryCanceled:
                status = "timeout"
            except Exception as e:  # noqa: BLE001
                status = f"error: {type(e).__name__}: {str(e).splitlines()[0][:150]}"
            med = statistics.median(times) if times else None
            summary[(n, engine)] = (status, med, nrows, h)
            med_txt = f"{med:8.3f} s" if med is not None else f"{status}"
            print(f"q{n:02d} {engine:<9} {med_txt}  rows={nrows}  hash={h}")

    with open(results_dir / f"runs_{args.tag}_{sf_tag}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tag", "sf", "query", "engine", "run", "seconds"])
        w.writerows(per_run)

    rows_out = []
    print(f"\n{'query':<6}{'postgres_s':>12}{'duckdb_s':>11}{'speedup':>9}  match")
    for n in qnums:
        pgs = summary.get((n, "postgres"), (None,) * 4)
        dks = summary.get((n, "duckdb"), (None,) * 4)
        pg_med, dk_med = pgs[1], dks[1]
        speed = pg_med / dk_med if pg_med and dk_med else None
        match = (pgs[3] == dks[3]) if pgs[3] and dks[3] else None
        rows_out.append([f"q{n:02d}", pgs[0], pg_med, dks[0], dk_med, speed, pgs[2], dks[2], match])
        fmt = lambda x: f"{x:.3f}" if x is not None else "-"
        pg_txt = fmt(pg_med) if pgs[0] in (None, "ok") else "timeout" if pgs[0] == "timeout" else "error"
        print(f"q{n:02d}  {pg_txt:>12}{fmt(dk_med):>11}{(f'{speed:.1f}x' if speed else '-'):>9}  {match}")

    with open(results_dir / f"summary_{args.tag}_{sf_tag}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query", "pg_status", "pg_median_s", "duck_status", "duck_median_s",
                    "speedup_pg_over_duck", "pg_rows", "duck_rows", "results_match"])
        w.writerows(rows_out)
    print(f"\nSaved results/summary_{args.tag}_{sf_tag}.csv and runs_{args.tag}_{sf_tag}.csv")


if __name__ == "__main__":
    main()

