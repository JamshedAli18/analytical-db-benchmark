-- B2: Top 10 busiest pickup zone and hour combinations
SELECT z.borough, z.zone_name, f.pickup_hour, count(*) AS trips
FROM fact_trips f
JOIN dim_zone z ON f.pickup_zone_key = z.zone_key
GROUP BY z.borough, z.zone_name, f.pickup_hour
ORDER BY trips DESC, z.zone_name, f.pickup_hour
LIMIT 10;
