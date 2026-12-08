-- Task 10a: partition lineitem by ship year and swap it in
\timing on
DROP TABLE IF EXISTS lineitem_part CASCADE;
CREATE TABLE lineitem_part (LIKE lineitem INCLUDING DEFAULTS) PARTITION BY RANGE (l_shipdate);
DO $$
BEGIN
    FOR y IN 1992..1998 LOOP
        EXECUTE format('CREATE TABLE lineitem_y%s PARTITION OF lineitem_part FOR VALUES FROM (%L) TO (%L)',
                       y, y || '-01-01', (y + 1) || '-01-01');
    END LOOP;
END $$;
INSERT INTO lineitem_part SELECT * FROM lineitem;
ALTER TABLE lineitem_part ADD PRIMARY KEY (l_orderkey, l_linenumber, l_shipdate);
CREATE INDEX ON lineitem_part (l_partkey, l_suppkey);
CREATE INDEX ON lineitem_part (l_suppkey);
CREATE INDEX ON lineitem_part (l_shipdate);
ANALYZE lineitem_part;
ALTER TABLE lineitem RENAME TO lineitem_plain;
ALTER TABLE lineitem_part RENAME TO lineitem;
SELECT tableoid::regclass AS partition, count(*) FROM lineitem GROUP BY 1 ORDER BY 1;
