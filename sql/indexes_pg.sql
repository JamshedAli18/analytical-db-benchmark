-- Task 9b: secondary indexes for TPC-H on PostgreSQL
\timing on
CREATE INDEX IF NOT EXISTS idx_lineitem_part_supp ON lineitem (l_partkey, l_suppkey);
CREATE INDEX IF NOT EXISTS idx_lineitem_suppkey   ON lineitem (l_suppkey);
CREATE INDEX IF NOT EXISTS idx_lineitem_shipdate  ON lineitem (l_shipdate);
CREATE INDEX IF NOT EXISTS idx_orders_custkey     ON orders (o_custkey);
CREATE INDEX IF NOT EXISTS idx_orders_orderdate   ON orders (o_orderdate);
CREATE INDEX IF NOT EXISTS idx_partsupp_suppkey   ON partsupp (ps_suppkey);
CREATE INDEX IF NOT EXISTS idx_customer_nationkey ON customer (c_nationkey);
CREATE INDEX IF NOT EXISTS idx_supplier_nationkey ON supplier (s_nationkey);
CREATE INDEX IF NOT EXISTS idx_nation_regionkey   ON nation (n_regionkey);
ANALYZE;

