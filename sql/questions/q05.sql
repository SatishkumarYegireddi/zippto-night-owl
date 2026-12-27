-- Q5. On-time % (delivered within the promised minutes) for night and day orders since launch.
-- Night orders are promised in 15 minutes and day orders in 10, so this is not like for like.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       count(*) AS orders,
       count(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
       100.0 * on_time_orders / orders AS on_time_pct
FROM fact_orders
WHERE since_launch
GROUP BY period
ORDER BY period DESC;
