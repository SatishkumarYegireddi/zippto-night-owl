-- STEP 1: load the raw files exactly as they are.
-- created_at stays as text because it holds two different formats
-- (IST without a marker, and UTC ending in "Z"). We convert it ourselves in step 2.

CREATE OR REPLACE TABLE raw_orders AS
SELECT *
FROM read_csv('{raw}/orders.csv', header = true,
              types = {'created_at': 'VARCHAR', 'delivered_minutes': 'DOUBLE',
                       'gmv': 'DOUBLE', 'discount': 'DOUBLE', 'delivery_fee': 'DOUBLE'});

CREATE OR REPLACE TABLE customers  AS SELECT * FROM read_csv('{raw}/customers.csv', header = true);
CREATE OR REPLACE TABLE stores     AS SELECT * FROM read_csv('{raw}/stores.csv', header = true);
CREATE OR REPLACE TABLE riders     AS SELECT * FROM read_csv('{raw}/riders.csv', header = true);
CREATE OR REPLACE TABLE experiment AS SELECT * FROM read_csv('{raw}/experiment_assignment.csv', header = true);
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv('{raw}/cost_rider_by_hour.csv', header = true);

-- The cost sheet is a small JSON file: one row, one column per cost.
CREATE OR REPLACE TABLE cost_sheet AS
SELECT gross_margin_on_goods,
       packaging_cost_per_order,
       night_store_cost_per_store_per_night_inr AS store_cost_per_night
FROM read_json('{raw}/cost_sheet.json');
