-- B1: Trips and revenue by month and payment type
SELECT d.month, d.month_name, p.payment_type_name,
       count(*)                      AS trips,
       round(sum(f.total_amount), 2) AS revenue,
       round(avg(f.total_amount), 2) AS avg_total
FROM fact_trips f
JOIN dim_date d    ON f.pickup_date_key = d.date_key
JOIN dim_payment p ON f.payment_type_key = p.payment_type_key
GROUP BY d.month, d.month_name, p.payment_type_name
ORDER BY d.month, trips DESC;
