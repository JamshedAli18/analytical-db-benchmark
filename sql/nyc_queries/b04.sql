-- B4: Credit-card tip rate by pickup borough, weekday vs weekend
SELECT z.borough,
       CASE WHEN d.is_weekend THEN 'weekend' ELSE 'weekday' END AS day_type,
       count(*)                                                 AS trips,
       round(100.0 * sum(f.tip_amount) / sum(f.fare_amount), 2) AS tip_rate_pct
FROM fact_trips f
JOIN dim_zone z ON f.pickup_zone_key = z.zone_key
JOIN dim_date d ON f.pickup_date_key = d.date_key
WHERE f.payment_type_key = 1 AND f.fare_amount > 0 AND NOT f.is_adjustment
GROUP BY z.borough, CASE WHEN d.is_weekend THEN 'weekend' ELSE 'weekday' END
ORDER BY z.borough, day_type;
