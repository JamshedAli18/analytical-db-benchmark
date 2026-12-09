# Analytical Database Benchmark & Data Warehouse

**PostgreSQL 19 (row store) vs DuckDB 2.0 (column store) on TPC-H and on a real NYC taxi data warehouse**

This project asks one question: **for analytical workloads, how much faster is a columnar engine than a tuned row-store database, and why?**
I answer it twice, first on the standard TPC-H benchmark and then on a star-schema warehouse built from 11.2 million real NYC taxi trips. Every query is run unchanged on both engines, every answer is checked to match, and every timing gap is explained from the query plans.

![Project pipeline](figures/pipeline_overview.png)

---

## Key results

| | PostgreSQL 19 | DuckDB 2.0 | Gap |
|---|---|---|---|
| TPC-H SF1, 20 queries, default config | 18.6 s | 0.92 s | ~20x |
| TPC-H SF1, best PostgreSQL setup (tuned + indexes) | 12.8 s | 0.92 s | ~14x |
| TPC-H Q17 and Q20 (correlated subqueries), no indexes | > 300 s (timeout) | 0.03 s | > 10,000x |
| TPC-H, 21 queries, SF1 -> SF2 (2x data) | 8.6 s -> 42.6 s (x5.0) | 0.89 s -> 2.14 s (x2.4) | 14x -> 37x |
| NYC warehouse, 5 business queries | 4.96 s | 0.38 s | ~13x |
| Storage, same data | 1,350 / 2,698 / 2,102 MB | 267 / 533 / 660 MB | 3-5x smaller |

All results were identical between the two engines (checked with an order-independent fingerprint of every query result).

**Main findings**
1. **Storage layout is the main reason.** For TPC-H Q1, PostgreSQL reads the whole lineitem table (~771 MB) to use 7 of its 16 columns. DuckDB reads only those 7 columns, compressed.
2. **The optimizer matters as much as storage.** DuckDB rewrites correlated subqueries into joins (decorrelation). PostgreSQL re-runs the subquery per row: 6,088 times for Q17, which takes about 58 minutes without an index.
3. **Indexes were the only PostgreSQL tuning step that clearly helped.** Extra memory and parallel workers sped up 18 queries but slowed Q9 and Q18, because the planner switched to a hash plan that spilled to disk in every worker.
4. **The row store scales worse on a small machine.** Once PostgreSQL's data no longer fits in memory (SF2, ~3 GB on an 8 GB laptop), join- and index-heavy queries slow down 10-14x for 2x data. DuckDB scales almost linearly.
5. **Schema design changes the size of the gap.** On the star schema the gap is ~13x, smaller than TPC-H at the same size (~37x), because star queries are one fact scan plus joins to tiny dimensions.

---

## Setup

| | |
|---|---|
| Hardware | Windows laptop, Intel Core i5-1235U, 8 GB RAM, no GPU |
| Software | Python 3.12, PostgreSQL 19.0, DuckDB 2.0.1, psycopg 3, pandas, matplotlib |
| Method | 1 warm-up run, then the median of 5 runs (baseline) or 3 runs (later steps). Timeout 300 s (baseline) or 60 s (later steps) |
| Correctness | Each result set is normalised (sorted rows, numbers rounded to 2 decimals) and hashed; the hashes must match across engines |

---

## Part A: TPC-H benchmark

TPC-H is the standard decision-support benchmark: 8 tables and 22 business queries. Data and queries were generated with DuckDB's `tpch` extension.

![TPC-H schema](figures/schema_tpch.png)

### A1. Baseline (scale factor 1, 8.7M rows)

PostgreSQL ran with its default settings and primary keys only. DuckDB was faster on every query, from 4.9x (Q16) to 49x (Q7), with a median of about 16x.

![TPC-H SF1 baseline](figures/chart_tpch_sf1_baseline.png)

### A2. Tuning PostgreSQL

Each step builds on the previous one:

| Step | What changed | 20-query total | Notes |
|---|---|---|---|
| Default | `shared_buffers` 128 MB, `work_mem` 4 MB, 2 parallel workers | 18.6 s | Q17, Q20 time out |
| + Memory & parallelism | 2 GB / 128 MB / 4 workers | 20.4 s | 18 queries faster, but Q9 2.8 -> 5.4 s and Q18 2.7 -> 7.9 s |
| + 9 secondary indexes | foreign keys, dates, `lineitem(l_partkey, l_suppkey)` (~170 MB) | **12.8 s** | Q17 > 300 s -> 0.56 s, Q20 > 300 s -> 0.08 s |
| + Partitioning | `lineitem` split by ship year (7 partitions) | 14.1 s | date-filtered queries faster (Q6 2.7x), joins slower |
| Materialised view (Q18 only) | pre-aggregated quantity per order (96 MB) | Q18: 4.9 s -> 0.04 s | needs a manual query rewrite and a 5.6 s refresh after each data change |

![PostgreSQL tuning](figures/chart_pg_tuning.png)

### A3. Why: query plans (`EXPLAIN ANALYZE`)

- **Q1 (scan-bound):** a parallel sequential scan of the full lineitem heap, ~771 MB, to use 7 of 16 columns. Column storage avoids this entirely.
- **Q17 (correlated subquery):** PostgreSQL runs the inner "average quantity for this part" query 6,088 times. With the index each run is a ~0.08 ms lookup; without it each run is a 0.57 s full scan (~58 min in total). DuckDB's plan computes the average once per part (204 groups) and joins it back.
- **Q18 (memory regression):** with 128 MB `work_mem`, the `GROUP BY l_orderkey` subquery is done separately in each of 4 worker processes, and each spills ~116 MB to disk (~1 GB RAM, ~465 MB temp files in total). With 4 MB, the planner instead streams lineitem in key order through the primary-key index, which was ~2.5x faster on this laptop.
- **Cache effects:** Q20 took 6.0 s with a cold cache (right after a restart) and 0.23 s warm. Benchmark numbers are warm-cache numbers.

Plans are saved in `results/plans/` (warm) and `results/plans_cold/` (cold).

### A4. Scaling: SF1 -> SF2 (17.3M rows)

![Scaling](figures/chart_scaling.png)

PostgreSQL slowed down 5x for 2x data: Q3 13x, Q9 14x, Q12 12x, Q18 at least 10x. Sequential scans such as Q1 grew only 2.5x. At SF2 PostgreSQL's data (~3 GB) is larger than its 2 GB cache, so random index and join access goes to disk. DuckDB grew 2.4x.

### A5. Storage

![Storage](figures/chart_storage.png)

---

## Part B: NYC taxi data warehouse

A star-schema warehouse built from the official NYC TLC yellow taxi trip records, January to March 2025 (11,198,026 trips). The same warehouse was built in both engines.

![NYC star schema](figures/schema_nyc_star.png)

### B1. ETL

- **Extract:** monthly Parquet files and the taxi zone lookup table.
- **Transform (DuckDB, ~29 s):** staging, validation, surrogate `trip_id`, dimensions, fact table. Unknown codes are mapped to "Unknown" dimension members instead of being dropped (e.g. 2,263,061 Flex Fare trips have no rate code).
- **Reject rules:** 916 rows (0.008%) moved to `etl_rejects` with a reason: distance over 100 miles (546), drop-off before pickup (298), duration over 24 hours (47), pickup outside Jan-Mar 2025 (25).
- **Load (PostgreSQL, ~190 s):** `COPY`, then a primary key, 6 foreign keys and 3 indexes. Creating the foreign keys verifies referential integrity.
- **Reconciliation:** raw rows = fact rows + rejected rows (11,198,026 = 11,197,110 + 916). All 7 tables have identical row counts in both engines, and total revenue matches exactly ($287,313,563.10).

### B2. Data quality

`results/dq_nyc.csv` lists 20 checks. No duplicate trips and no missing keys. Missing passenger counts appear only on Flex Fare trips, and every Flex Fare trip has one. Three findings needed a closer look (`results/dq_diagnose.txt`):

| Finding | Rows | Explanation |
|---|---|---|
| `total_amount` does not equal the sum of its fee columns | 3.77M (33.7%) | The differences are exact fee amounts (+$2.50, -$3.25, -$1.75, -$0.75), and 83.5% of Flex Fare trips are affected. Fees seem to be missing from, or counted twice in, the component columns. `total_amount` is therefore used as the revenue figure. *(Likely explanation, not confirmed.)* |
| Congestion relief zone fee charged before it started (5 Jan 2025) | 400 | All on 4 January between 21:58 and 23:59, all $0.75: some meters appear to have started charging ~2 hours early. *(Not confirmed.)* |
| Airport fee on pickups outside JFK/LaGuardia | 24,878 (0.22%) | 94% are in East Elmhurst, the zone next to LaGuardia, at the standard $1.75: most likely LaGuardia pickups recorded in the neighbouring zone. A few hundred Manhattan trips look like real billing errors. |

### B3. Business questions

Same SQL on both engines (`sql/nyc_queries/`), answers in `results/answers/`.

![NYC query times](figures/chart_nyc_queries.png)

| Question | Answer |
|---|---|
| B1 Trips and revenue by month and payment type | Credit cards dominate (2.3-2.7M trips a month, ~$28-29 average). Flex Fare trips grew from 540k in January to 807k in February. February disputes show 73k trips but only $65k revenue (likely refunds). |
| B2 Busiest pickup zone and hour | Midtown Center at 5-8 pm holds the top spots (~50k trips at 6 pm); Times Square peaks at 9-10 pm. |
| B3 Congestion relief zone fee | Share of Manhattan pickups charged rose from 69% (January, fee started on the 5th) to 78% (February); $1.59M and $1.83M collected. |
| B4 Credit-card tip rate | ~24% in Manhattan, ~20% in Queens, 4-9% in Brooklyn, ~1% in the Bronx. |
| B5 Airport pickups | JFK: ~$81, 15 miles, ~40 min. LaGuardia: ~$67-77, 9.5 miles, ~28 min. Newark pickups (~350 a month) average ~$100 for under 1 mile, which points to mis-recorded trips. |

---

## Limitations

- One laptop, one run session per setup; timings vary between sessions (a repeat of the baseline is kept in `results/*_baseline_repeat_sf1.*`).
- Warm-cache timings. The engines were used with their own defaults (DuckDB: 12 threads; PostgreSQL: up to 2 or 4 parallel workers), not equalised.
- Later steps used 3 runs and a 60 s timeout instead of 5 runs and 300 s, to keep run times short.
- Queries come from DuckDB's TPC-H generator, whose parameters are fixed for SF1 (so Q11 is not spec-exact at SF2). **These are not official TPC-H results** and are not comparable with published TPC-H numbers.
- `EXPLAIN ANALYZE` adds timing overhead, so plans are used to explain structure, not to measure speed.
- The data quality explanations are hypotheses from the data, not confirmed with the TLC.

---

## Repository structure

```
sql/
  schema_pg.sql            TPC-H tables for PostgreSQL
  indexes_pg.sql           9 secondary indexes
  partition_pg.sql         partition lineitem by ship year (unpartition_pg.sql undoes it)
  mv_pg.sql                materialised view for Q18
  queries/q01-q22.sql      TPC-H queries
  dw_schema_pg.sql         NYC star schema for PostgreSQL
  nyc_queries/b01-b05.sql  business questions
src/
  generate_tpch.py   load_postgres.py   benchmark.py   explain_plans.py
  inspect_nyc.py     etl_nyc.py         dq_nyc.py      dq_diagnose.py     bench_nyc.py
results/                   timings, environment settings, plans, data quality report, query answers
figures/                   diagrams and charts used in this README
```

---

## How to run

**1. Setup**

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

Create a `.env` file (not committed):

```
PGHOST=localhost
PGPORT=5432
PGUSER=postgres
PGPASSWORD=your_password
PGDATABASE=tpch
```

**2. TPC-H**

```bash
python src/generate_tpch.py --sf 1
psql -U postgres -c "CREATE DATABASE tpch;"
python src/load_postgres.py --sf 1
python src/benchmark.py --runs 5 --tag baseline

# tuned config: ALTER SYSTEM shared_buffers 2GB, work_mem 128MB, effective_cache_size 5GB,
# max_parallel_workers_per_gather 4, max_parallel_workers 8, then restart PostgreSQL
python src/benchmark.py --engines postgres --runs 5 --tag pg_config
psql -U postgres -d tpch -f sql/indexes_pg.sql
python src/benchmark.py --engines postgres --runs 3 --timeout 60 --tag pg_indexes
psql -U postgres -d tpch -f sql/partition_pg.sql
python src/benchmark.py --engines postgres --runs 3 --timeout 60 --tag pg_partition
psql -U postgres -d tpch -f sql/unpartition_pg.sql
psql -U postgres -d tpch -f sql/mv_pg.sql
python src/explain_plans.py

# scale test
python src/generate_tpch.py --sf 2
psql -U postgres -c "CREATE DATABASE tpch_sf2;"
set PGDATABASE=tpch_sf2           # PowerShell: $env:PGDATABASE = "tpch_sf2"
python src/load_postgres.py --sf 2
psql -U postgres -d tpch_sf2 -f sql/indexes_pg.sql
python src/benchmark.py --sf 2 --runs 3 --timeout 60 --tag scale
```

**3. NYC taxi warehouse**

Download `yellow_tripdata_2025-01.parquet` to `-03.parquet` and `taxi_zone_lookup.csv` from the [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) page into `data/nyc/`, then:

```bash
python src/inspect_nyc.py
python src/etl_nyc.py
python src/dq_nyc.py
python src/dq_diagnose.py
python src/bench_nyc.py
```

---

## Data sources

- **TPC-H:** generated locally with DuckDB's `tpch` extension (TPC-H is a benchmark of the Transaction Processing Performance Council).
- **NYC taxi trips:** [NYC Taxi & Limousine Commission Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), yellow taxi, January-March 2025, and the TLC yellow taxi data dictionary.

Raw and generated data (`data/`) are not included in the repository.

---

**Author:** Jamshed Ali · [github.com/JamshedAli18](https://github.com/JamshedAli18)
