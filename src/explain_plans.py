"""Task 11: capture query plans (PostgreSQL EXPLAIN ANALYZE + DuckDB EXPLAIN ANALYZE)."""
import re
from pathlib import Path

import duckdb
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
PLANS = ROOT / "results" / "plans"
SECONDARY_INDEXES = [
    "idx_lineitem_part_supp", "idx_lineitem_suppkey", "idx_lineitem_shipdate",
    "idx_orders_custkey", "idx_orders_orderdate", "idx_partsupp_suppkey",
    "idx_customer_nationkey", "idx_supplier_nationkey", "idx_nation_regionkey",
]
PG_PATTERN = (r"Execution Time|SubPlan|Seq Scan|Index Scan|Index Only Scan|Bitmap Heap|"
              r"Workers Launched|Batches|Disk|Sort Method|Hash Join|Nested Loop|Merge Join|Memoize")
DUCK_PATTERN = r"Total Time|SCAN|JOIN|AGGREGATE|DELIM|TOP_N|ORDER"


def query(n):
    return (ROOT / "sql" / "queries" / f"q{n:02d}.sql").read_text(encoding="utf-8-sig").strip().rstrip(";")


def show(title, lines, pattern, limit=25):
    print(f"\n=== {title} ===")
    print("  " + lines[0].strip()[:150])
    shown, last = 0, None
    for ln in lines[1:]:
        if re.search(pattern, ln) and ln != last:
            print("  " + ln.rstrip()[:150])
            last = ln
            shown += 1
            if shown >= limit:
                print("  ...")
                break


def pg_plan(conn, name, sql, analyze=True, setup=()):
    with conn.transaction(force_rollback=True):
        for s in setup:
            conn.execute(s)
        opts = "ANALYZE, BUFFERS" if analyze else "COSTS"
        lines = [r[0] for r in conn.execute(f"EXPLAIN ({opts}) {sql}").fetchall()]
    (PLANS / f"pg_{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    show(f"PostgreSQL {name}", lines, PG_PATTERN)
    for ln in lines:
        m = re.search(r"Buffers: shared(?: hit=(\d+))?(?: read=(\d+))?", ln)
        if m:
            pages = sum(int(x) for x in m.groups() if x)
            print(f"  -> data touched ~{pages * 8 / 1024:.0f} MB ({pages:,} pages of 8 KB)")
            break


def duck_plan(duck, name, sql):
    text = duck.execute("EXPLAIN ANALYZE " + sql).fetchall()[0][1]
    (PLANS / f"duckdb_{name}.txt").write_text(text, encoding="utf-8")
    clean = [" ".join(re.sub(r"[\u2500-\u257f]", " ", ln).split()) for ln in text.splitlines()]
    clean = [c for c in clean if c]
    show(f"DuckDB {name}", clean or ["(empty)"], DUCK_PATTERN, limit=30)


def main():
    load_dotenv(ROOT / ".env")
    PLANS.mkdir(parents=True, exist_ok=True)
    drop_all = [f"DROP INDEX {i}" for i in SECONDARY_INDEXES]

    with psycopg.connect(autocommit=True) as conn:
        conn.execute("SET statement_timeout = '120s'")
        # Q1: scan-bound aggregate
        pg_plan(conn, "q01", query(1))
        # Q17 / Q20: correlated subqueries, with vs without indexes (no-index plan is estimate only)
        pg_plan(conn, "q17_indexes", query(17))
        pg_plan(conn, "q17_no_indexes", query(17), analyze=False, setup=drop_all)
        pg_plan(conn, "q20_indexes", query(20))
        pg_plan(conn, "q20_no_indexes", query(20), analyze=False, setup=drop_all)
        # Q18: tuned config vs default memory/parallel settings
        pg_plan(conn, "q18_tuned", query(18))
        pg_plan(conn, "q18_default_mem", query(18),
                setup=["SET LOCAL work_mem = '4MB'", "SET LOCAL max_parallel_workers_per_gather = 2"])

    duck = duckdb.connect(str(ROOT / "data" / "tpch_sf1.duckdb"), read_only=True)
    for n in (1, 17, 18):
        duck_plan(duck, f"q{n:02d}", query(n))
    duck.close()
    print(f"\nFull plans saved in {PLANS}")


if __name__ == "__main__":
    main()
