-- =============================================================================
-- 01_dimensions.sql
-- Purpose : Build analytical dimension tables in the `mart` schema.
--           Preserves clean canonical keys and attributes without modifying
--           raw.* or stg.* tables. Safe to re-run (idempotent).
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS mart;

-- -----------------------------------------------------------------------------
-- 1. mart.dim_customers
--    Grain : 1 row per registered customer (PK: customer_id)
--    Lineage: stg.customers LEFT JOIN stg.experiment_assignment (1:1 verified)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.dim_customers AS
SELECT
    c.customer_id,
    c.city,
    c.signup_date,
    e.experiment_group,
    e.assigned_at AS experiment_assigned_at,
    (c.signup_date < DATE '2026-09-28') AS signed_up_before_launch
FROM stg.customers c
LEFT JOIN stg.experiment_assignment e
    ON c.customer_id = e.customer_id;

-- -----------------------------------------------------------------------------
-- 2. mart.dim_stores
--    Grain : 1 row per dark store (PK: store_id)
--    Lineage: stg.stores
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.dim_stores AS
SELECT
    store_id,
    city,
    night_enabled
FROM stg.stores;

-- -----------------------------------------------------------------------------
-- 3. mart.dim_riders
--    Grain : 1 row per delivery rider (PK: rider_id)
--    Lineage: stg.riders
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.dim_riders AS
SELECT
    rider_id,
    city
FROM stg.riders;

-- -----------------------------------------------------------------------------
-- 4. mart.dim_date
--    Grain : 1 row per calendar date across the full 16-week observation window
--            (PK: date_key). Built via generate_series(), NOT from order rows,
--            so zero-order days are always represented.
--    Window: 2026-08-03 (Mon, Week 1) through 2026-11-22 (Sun, Week 16) = 112 days.
--            Launch date: 2026-09-28 (Mon, Week 9) = 56 post-launch days.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.dim_date AS
WITH bounds AS (
    SELECT
        MIN(CAST(created_at_ist AS DATE)) AS min_date,
        MAX(CAST(created_at_ist AS DATE)) AS max_date
    FROM stg.delivered_orders
),
series AS (
    SELECT CAST(d AS DATE) AS date_key
    FROM bounds,
         generate_series(bounds.min_date, bounds.max_date, INTERVAL 1 DAY) AS t(d)
)
SELECT
    date_key,
    date_key AS full_date,
    EXTRACT(YEAR FROM date_key)::INTEGER AS year_num,
    EXTRACT(MONTH FROM date_key)::INTEGER AS month_num,
    strftime(date_key, '%B') AS month_name,
    EXTRACT(DAY FROM date_key)::INTEGER AS day_of_month,
    EXTRACT(ISODOW FROM date_key)::INTEGER AS iso_day_of_week, -- 1=Mon .. 7=Sun
    strftime(date_key, '%a') AS day_name_short,
    (EXTRACT(ISODOW FROM date_key) IN (6, 7)) AS is_weekend,
    (date_diff('day', DATE '2026-08-03', date_key) // 7 + 1)::INTEGER AS week_num,
    (date_key >= DATE '2026-09-28') AS since_launch,
    (date_key >= DATE '2026-09-28') AS is_night_eligible_date
FROM series
ORDER BY date_key;

-- -----------------------------------------------------------------------------
-- 5. mart.dim_hour_band
--    Grain : 1 row per hour of day 0..23 (PK: hour_ist)
--    Lineage: stg.cost_rider_by_hour
--    Note  : Hour bands align cleanly with the night definition (00:00-03:59 IST)
--            and rider-cost tiers (₹58 night, ₹42 shoulder, ₹34 day).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.dim_hour_band AS
SELECT
    hour AS hour_ist,
    CASE
        WHEN hour BETWEEN 0 AND 3   THEN '00-03 Night'
        WHEN hour BETWEEN 4 AND 5   THEN '04-05 Early Morning'
        WHEN hour BETWEEN 6 AND 11  THEN '06-11 Morning'
        WHEN hour BETWEEN 12 AND 16 THEN '12-16 Afternoon'
        WHEN hour BETWEEN 17 AND 21 THEN '17-21 Evening'
        WHEN hour BETWEEN 22 AND 23 THEN '22-23 Late Evening'
    END AS hour_band,
    CASE
        WHEN hour BETWEEN 0 AND 3   THEN 1
        WHEN hour BETWEEN 4 AND 5   THEN 2
        WHEN hour BETWEEN 6 AND 11  THEN 3
        WHEN hour BETWEEN 12 AND 16 THEN 4
        WHEN hour BETWEEN 17 AND 21 THEN 5
        WHEN hour BETWEEN 22 AND 23 THEN 6
    END AS hour_band_sort,
    (hour BETWEEN 0 AND 3) AS is_night,
    CASE WHEN hour BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS day_night_band,
    rider_cost_per_order AS rider_cost_per_order_inr
FROM stg.cost_rider_by_hour
ORDER BY hour;
