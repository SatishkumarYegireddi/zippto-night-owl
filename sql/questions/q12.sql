-- Q12. Experiment: night orders per ASSIGNED user in each group since launch, and the % lift.
-- Starts from the assignment table, so users with no night orders are counted.
WITH per_group AS (
    SELECT e.experiment_group,
           count(DISTINCT e.customer_id) AS assigned_users,
           count(f.order_id)             AS night_orders
    FROM experiment e
    LEFT JOIN fact_orders f
           ON f.customer_id = e.customer_id AND f.since_launch AND f.is_night
    GROUP BY e.experiment_group
)
SELECT t.assigned_users AS free_users,    t.night_orders AS free_night_orders,
       c.assigned_users AS control_users, c.night_orders AS control_night_orders,
       1.0 * t.night_orders / t.assigned_users AS free_orders_per_user,
       1.0 * c.night_orders / c.assigned_users AS control_orders_per_user,
       100.0 * (free_orders_per_user / control_orders_per_user - 1) AS lift_pct
FROM per_group t, per_group c
WHERE t.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
