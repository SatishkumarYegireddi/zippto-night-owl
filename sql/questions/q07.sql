-- Q7. Which city has the most negative contribution margin per night order?
WITH night AS (
    SELECT city, count(*) AS night_orders, sum(variable_margin) AS margin_before_store_cost
    FROM fact_orders
    WHERE since_launch AND is_night
    GROUP BY city
), cost AS (
    SELECT city, sum(store_cost) AS store_cost FROM store_nights GROUP BY city
)
SELECT city, night_orders, margin_before_store_cost, store_cost,
       (margin_before_store_cost - store_cost) / night_orders AS margin_per_night_order
FROM night JOIN cost USING (city)
ORDER BY margin_per_night_order;
