-- Q11. How many raw rows have timestamps in UTC?
-- Counted on the untouched raw file, before anything is removed.
SELECT count(*) AS utc_rows,
       (SELECT count(*) FROM raw_orders) AS raw_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
