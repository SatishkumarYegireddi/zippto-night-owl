-- Q9. Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
-- A refund counts in the period of the order it belongs to.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       sum(gmv) AS gmv,
       sum(refund_amount) AS refunded_gmv,
       100.0 * sum(refund_amount) / sum(gmv) AS refund_rate_pct
FROM fact_orders
WHERE since_launch
GROUP BY period
ORDER BY period DESC;
