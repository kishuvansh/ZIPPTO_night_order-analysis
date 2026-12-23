-- =============================================================================
-- 01_stg_dimensions.sql
-- Purpose : Standardise all 6 supporting/dimension tables from raw -> stg.
--           Preserves original raw values alongside typed & canonical columns.
--           Never modifies raw.* tables. Safe to re-run (idempotent).
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS stg;
CREATE SCHEMA IF NOT EXISTS audit;

-- -----------------------------------------------------------------------------
-- 1. stg.customers
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg.customers AS
WITH base AS (
    SELECT
        TRIM(customer_id) AS customer_id,
        city AS city_raw,
        LOWER(TRIM(city)) AS city_trimmed_lower,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE NULL
        END AS city,
        signup_date AS signup_date_raw,
        TRY_CAST(signup_date AS DATE) AS signup_date
    FROM raw.customers
)
SELECT
    customer_id,
    city_raw,
    city,
    (city IS NOT NULL) AS is_city_mapped,
    signup_date_raw,
    signup_date,
    (signup_date IS NOT NULL) AS is_signup_date_valid
FROM base;

-- -----------------------------------------------------------------------------
-- 2. stg.stores
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg.stores AS
WITH base AS (
    SELECT
        TRIM(store_id) AS store_id,
        city AS city_raw,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE NULL
        END AS city,
        night_enabled AS night_enabled_raw,
        CASE LOWER(TRIM(night_enabled))
            WHEN 'true'  THEN TRUE
            WHEN 'false' THEN FALSE
            ELSE NULL
        END AS night_enabled
    FROM raw.stores
)
SELECT
    store_id,
    city_raw,
    city,
    (city IS NOT NULL) AS is_city_mapped,
    night_enabled_raw,
    night_enabled
FROM base;

-- -----------------------------------------------------------------------------
-- 3. stg.riders
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg.riders AS
WITH base AS (
    SELECT
        TRIM(rider_id) AS rider_id,
        city AS city_raw,
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE NULL
        END AS city
    FROM raw.riders
)
SELECT
    rider_id,
    city_raw,
    city,
    (city IS NOT NULL) AS is_city_mapped
FROM base;

-- -----------------------------------------------------------------------------
-- 4. stg.experiment_assignment
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg.experiment_assignment AS
SELECT
    TRIM(customer_id) AS customer_id,
    experiment_group AS experiment_group_raw,
    LOWER(TRIM(experiment_group)) AS experiment_group,
    (LOWER(TRIM(experiment_group)) IN ('control', 'free_delivery')) AS is_valid_group,
    assigned_at AS assigned_at_raw,
    TRY_CAST(assigned_at AS DATE) AS assigned_at,
    (TRY_CAST(assigned_at AS DATE) IS NOT NULL) AS is_assigned_at_valid
FROM raw.experiment_assignment;

-- -----------------------------------------------------------------------------
-- 5. stg.cost_rider_by_hour
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg.cost_rider_by_hour AS
SELECT
    hour AS hour_raw,
    TRY_CAST(hour AS INTEGER) AS hour,
    rider_cost_per_order AS rider_cost_per_order_raw,
    TRY_CAST(rider_cost_per_order AS DECIMAL(10, 2)) AS rider_cost_per_order
FROM raw.cost_rider_by_hour
ORDER BY TRY_CAST(hour AS INTEGER);

-- -----------------------------------------------------------------------------
-- 6. stg.cost_sheet
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg.cost_sheet AS
SELECT
    CAST(gross_margin_on_goods AS DECIMAL(6, 4)) AS gross_margin_on_goods,
    CAST(packaging_cost_per_order AS DECIMAL(10, 2)) AS packaging_cost_per_order,
    CAST(night_store_cost_per_store_per_night_inr AS DECIMAL(12, 2)) AS night_store_cost_per_store_per_night_inr,
    notes
FROM raw.cost_sheet;
