-- STEP 2: clean the orders.

-- 2a. Every city spelling found in the raw file, mapped to one official name.
--     Spellings are compared in lower case with spaces trimmed.
CREATE OR REPLACE TABLE city_map (spelling VARCHAR PRIMARY KEY, city VARCHAR);
INSERT INTO city_map VALUES
  ('bengaluru', 'Bengaluru'), ('bangalore', 'Bengaluru'), ('blr', 'Bengaluru'),
  ('mumbai', 'Mumbai'),       ('bombay', 'Mumbai'),
  ('gurugram', 'Gurugram'),   ('gurgaon', 'Gurugram'),
  ('hyderabad', 'Hyderabad'), ('hyd', 'Hyderabad');

-- 2b. Put every timestamp in IST and fix the city name.
--     Rows ending in "Z" are UTC, so they get +5h30m. The others are already IST.
--     This happens BEFORE we work out night, week or launch.
CREATE OR REPLACE TABLE orders_ist AS
SELECT r.* EXCLUDE (city, created_at),
       r.city       AS raw_city,
       r.created_at AS raw_created_at,
       m.city       AS city,
       r.created_at LIKE '%Z' AS is_utc,
       CASE WHEN r.created_at LIKE '%Z'
            THEN try_strptime(r.created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
            ELSE try_strptime(r.created_at, '%Y-%m-%d %H:%M:%S')
       END AS placed_at
FROM raw_orders r
LEFT JOIN city_map m ON lower(trim(r.city)) = m.spelling;

-- 2c. Orders without refund rows, one row per order_id.
--     Copies of an order never disagree on money, status or time after step 2b
--     (tests/test_real_data.py checks this), so the rule only has to be repeatable:
--     keep the "app" copy first, then the first one alphabetically.
CREATE OR REPLACE TABLE orders_dedup AS
SELECT *
FROM orders_ist
WHERE status <> 'REFUNDED'
QUALIFY row_number() OVER (PARTITION BY order_id
                           ORDER BY source_system, raw_created_at, raw_city) = 1;

-- 2d. Refunds: remove repeated refund rows, then add them up per original order.
--     A refund's id is the original order id plus "-R", so we cut the "-R" off.
CREATE OR REPLACE TABLE refunds AS
SELECT original_order_id, sum(refund_amount) AS refund_amount, count(*) AS refund_rows
FROM (
    SELECT DISTINCT order_id AS refund_id,
           regexp_replace(order_id, '-R$', '') AS original_order_id,
           -gmv AS refund_amount
    FROM orders_ist
    WHERE status = 'REFUNDED'
)
GROUP BY original_order_id;

-- 2e. The clean table: real (not test) orders that were delivered.
--     The refund is attached to its order, so it follows the ORDER's time of day,
--     not the refund's own timestamp (which is always 6 hours later).
CREATE OR REPLACE TABLE orders_clean AS
SELECT o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.placed_at,
       o.gmv, o.discount, o.delivery_fee, o.promo_code,
       o.promised_minutes, o.delivered_minutes,
       coalesce(r.refund_amount, 0) AS refund_amount
FROM orders_dedup o
LEFT JOIN refunds r ON r.original_order_id = o.order_id
WHERE NOT o.is_test
  AND o.status = 'DELIVERED';
