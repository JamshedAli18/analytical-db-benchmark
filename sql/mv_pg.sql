-- Task 10b: materialised view for Q18 (large-volume customers)
\timing on
DROP MATERIALIZED VIEW IF EXISTS mv_order_qty;

-- build cost
CREATE MATERIALIZED VIEW mv_order_qty AS
SELECT l_orderkey, sum(l_quantity) AS total_qty
FROM lineitem
GROUP BY l_orderkey;
CREATE INDEX ON mv_order_qty (total_qty);
ANALYZE mv_order_qty;

-- correctness: original Q18 vs rewritten Q18 (count + checksum must match)
SELECT 'original' AS version, count(*), sum(o_totalprice), sum(qty) FROM (
    SELECT c_name, c_custkey, o_orderkey, o_orderdate, o_totalprice, sum(l_quantity) AS qty
    FROM customer, orders, lineitem
    WHERE o_orderkey IN (SELECT l_orderkey FROM lineitem GROUP BY l_orderkey HAVING sum(l_quantity) > 300)
      AND c_custkey = o_custkey AND o_orderkey = l_orderkey
    GROUP BY c_name, c_custkey, o_orderkey, o_orderdate, o_totalprice
    ORDER BY o_totalprice DESC, o_orderdate LIMIT 100) t;

SELECT 'with_mv' AS version, count(*), sum(o_totalprice), sum(qty) FROM (
    SELECT c_name, c_custkey, o_orderkey, o_orderdate, o_totalprice, m.total_qty AS qty
    FROM customer, orders, mv_order_qty m
    WHERE m.total_qty > 300 AND o_orderkey = m.l_orderkey AND c_custkey = o_custkey
    ORDER BY o_totalprice DESC, o_orderdate LIMIT 100) t;

-- read time with MV (3 runs)
SELECT count(*) FROM (SELECT o_orderkey FROM customer, orders, mv_order_qty m
    WHERE m.total_qty > 300 AND o_orderkey = m.l_orderkey AND c_custkey = o_custkey
    ORDER BY o_totalprice DESC, o_orderdate LIMIT 100) t;
SELECT count(*) FROM (SELECT o_orderkey FROM customer, orders, mv_order_qty m
    WHERE m.total_qty > 300 AND o_orderkey = m.l_orderkey AND c_custkey = o_custkey
    ORDER BY o_totalprice DESC, o_orderdate LIMIT 100) t;
SELECT count(*) FROM (SELECT o_orderkey FROM customer, orders, mv_order_qty m
    WHERE m.total_qty > 300 AND o_orderkey = m.l_orderkey AND c_custkey = o_custkey
    ORDER BY o_totalprice DESC, o_orderdate LIMIT 100) t;

-- maintenance cost
REFRESH MATERIALIZED VIEW mv_order_qty;

SELECT pg_size_pretty(pg_total_relation_size('mv_order_qty')) AS mv_size;
