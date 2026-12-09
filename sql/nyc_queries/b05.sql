-- B5: Airport pickups (JFK, LaGuardia, Newark) by month
SELECT z.zone_name AS airport, d.month, d.month_name,
       count(*)                       AS trips,
       round(avg(f.total_amount), 2)  AS avg_total,
       round(avg(f.trip_distance), 2) AS avg_miles,
       round(avg(f.duration_min), 1)  AS avg_minutes
FROM fact_trips f
JOIN dim_zone z ON f.pickup_zone_key = z.zone_key
JOIN dim_date d ON f.pickup_date_key = d.date_key
WHERE z.zone_name IN ('JFK Airport', 'LaGuardia Airport', 'Newark Airport')
  AND NOT f.is_adjustment
GROUP BY z.zone_name, d.month, d.month_name
ORDER BY airport, d.month;
