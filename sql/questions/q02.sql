-- Q2. Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS city_rank,
       city,
       sum(gmv)                 AS gmv,
       sum(refund_amount)       AS refunds,
       sum(gmv - refund_amount) AS net_gmv
FROM fact_orders
WHERE since_launch
GROUP BY city
ORDER BY city_rank;
