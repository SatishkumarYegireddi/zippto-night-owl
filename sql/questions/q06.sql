-- Q6. Contribution margin per order for night and day orders since launch.
-- The store cost comes from store_nights (every open store, every night), so nights
-- with no orders are included.
WITH totals AS (
    SELECT is_night, count(*) AS orders, sum(variable_margin) AS margin_before_store_cost
    FROM fact_orders
    WHERE since_launch
    GROUP BY is_night
), bill AS (
    SELECT TRUE AS is_night, sum(store_cost) AS store_cost FROM store_nights
    UNION ALL
    SELECT FALSE, 0
)
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       orders,
       margin_before_store_cost,
       store_cost,
       (margin_before_store_cost - store_cost) / orders AS margin_per_order
FROM totals JOIN bill USING (is_night)
ORDER BY period DESC;
