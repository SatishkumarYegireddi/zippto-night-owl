-- STEP 3: work out the contribution margin of every order.

-- 3a. Add the time columns that every later query uses.
--     Night = hours 0,1,2,3 (00:00:00 to 03:59:59 IST). Launch = 28 Sep 2026, 00:00 IST.
--     Week 1 starts on Monday 3 Aug 2026, so launch is the first day of week 9.
CREATE OR REPLACE TABLE orders_timed AS
SELECT o.*,
       CAST(o.placed_at AS DATE)                                AS order_date,
       hour(o.placed_at)                                        AS order_hour,
       date_diff('day', DATE '2026-08-03', CAST(o.placed_at AS DATE)) // 7 + 1 AS week_no,
       hour(o.placed_at) < 4                                    AS is_night,
       o.placed_at >= TIMESTAMP '2026-09-28 00:00:00'           AS since_launch
FROM orders_clean o;

-- 3b. The night store bill: every night-enabled store x every night since launch.
--     It is built from stores and dates, NOT from orders, so a store that was open
--     and sold nothing would still be charged.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d.night AS DATE) AS night,
       date_diff('day', DATE '2026-08-03', CAST(d.night AS DATE)) // 7 + 1 AS week_no,
       c.store_cost_per_night AS store_cost,
       (SELECT count(*) FROM orders_timed o
         WHERE o.store_id = s.store_id AND o.order_date = CAST(d.night AS DATE)
           AND o.is_night AND o.since_launch) AS night_orders
FROM stores s
CROSS JOIN (SELECT unnest(generate_series(TIMESTAMP '2026-09-28',
                   (SELECT max(order_date) FROM orders_timed)::TIMESTAMP,
                   INTERVAL 1 DAY)) AS night) d
CROSS JOIN cost_sheet c
WHERE s.night_enabled;

-- 3c. One row per order with every step of the margin.
--     net revenue = 22% x (GMV - discount) + delivery fee          (from the cost sheet)
--     variable margin = net revenue - rider - packaging
--     margin = variable margin - this order's share of its store's Rs 2,300 for that night
CREATE OR REPLACE TABLE fact_orders AS
SELECT t.*,
       e.experiment_group,
       t.delivered_minutes <= t.promised_minutes                              AS on_time,
       c.gross_margin_on_goods * (t.gmv - t.discount) + t.delivery_fee        AS net_revenue,
       rc.rider_cost_per_order                                                AS rider_cost,
       c.packaging_cost_per_order                                             AS packaging_cost,
       net_revenue - rider_cost - packaging_cost                              AS variable_margin,
       CASE WHEN t.is_night AND t.since_launch
            THEN sn.store_cost / sn.night_orders ELSE 0 END                   AS store_cost_share,
       variable_margin - store_cost_share                                     AS margin
FROM orders_timed t
JOIN rider_cost rc ON rc.hour = t.order_hour
CROSS JOIN cost_sheet c
LEFT JOIN experiment e ON e.customer_id = t.customer_id
LEFT JOIN store_nights sn ON sn.store_id = t.store_id AND sn.night = t.order_date AND t.is_night;
