-- B3: Congestion relief zone fee by month and pickup borough
SELECT d.month, d.month_name, z.borough,
       count(*)                                                              AS trips,
       count(*) FILTER (WHERE f.cbd_congestion_fee > 0)                      AS charged_trips,
       round(100.0 * count(*) FILTER (WHERE f.cbd_congestion_fee > 0) / count(*), 1) AS pct_charged,
       round(sum(f.cbd_congestion_fee), 2)                                   AS fee_collected
FROM fact_trips f
JOIN dim_date d ON f.pickup_date_key = d.date_key
JOIN dim_zone z ON f.pickup_zone_key = z.zone_key
GROUP BY d.month, d.month_name, z.borough
ORDER BY d.month, fee_collected DESC NULLS LAST;
