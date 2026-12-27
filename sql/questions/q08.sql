-- Q8. Night repeat rate: of customers with a night order since launch, what % placed 2 or more?
WITH per_customer AS (
    SELECT customer_id, count(*) AS night_orders
    FROM fact_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT count(*) AS night_customers,
       count(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
       100.0 * repeat_customers / night_customers AS night_repeat_rate_pct
FROM per_customer;
