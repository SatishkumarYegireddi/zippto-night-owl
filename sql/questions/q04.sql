-- Q4. Average order value (GMV) of night and of day orders since launch.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       count(*) AS orders,
       sum(gmv) / count(*) AS avg_order_value
FROM fact_orders
WHERE since_launch
GROUP BY period
ORDER BY period DESC;
