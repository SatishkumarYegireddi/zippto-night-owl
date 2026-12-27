-- Q3. Share of orders since launch that are night orders (%).
SELECT count(*) FILTER (WHERE is_night) AS night_orders,
       count(*)                         AS all_orders,
       100.0 * night_orders / all_orders AS night_share_pct
FROM fact_orders
WHERE since_launch;
