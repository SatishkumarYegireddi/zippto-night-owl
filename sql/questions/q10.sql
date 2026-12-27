-- Q10. How many duplicate order rows did you remove?
-- Extra copies of an order_id among ORDER rows. Repeated refund rows are shown separately.
SELECT count(*) FILTER (WHERE status <> 'REFUNDED')
         - count(DISTINCT order_id) FILTER (WHERE status <> 'REFUNDED') AS duplicate_order_rows,
       count(*) FILTER (WHERE status = 'REFUNDED')
         - count(DISTINCT order_id) FILTER (WHERE status = 'REFUNDED')  AS duplicate_refund_rows
FROM raw_orders;
