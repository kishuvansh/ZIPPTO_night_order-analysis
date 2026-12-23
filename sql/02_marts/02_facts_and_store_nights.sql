-- =============================================================================
-- 02_facts_and_store_nights.sql
-- Purpose : Build core fact tables and the complete night-enabled store-night
--           fixed-cost calendar in the `mart` schema.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. mart.fact_orders
--    Grain  : 1 row per unique, non-test, DELIVERED order (PK: order_id)
--    Lineage: stg.delivered_orders INNER JOIN mart.dim_hour_band
--             LEFT JOIN mart.dim_date, mart.dim_customers
--    Note   : Refunds are NOT stored as rows here; they live in mart.fact_refunds.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.fact_orders AS
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city,
    CAST(d.created_at_ist AS DATE) AS order_date,
    EXTRACT(HOUR FROM d.created_at_ist)::INTEGER AS order_hour_ist,
    d.created_at_ist,
    d.created_at_utc,
    dt.week_num,
    dt.since_launch,
    hb.hour_band,
    hb.hour_band_sort,
    hb.is_night,
    hb.day_night_band,
    c.experiment_group,
    d.source_system,
    d.is_raw_utc,
    d.status,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    (d.delivered_minutes <= d.promised_minutes) AS is_on_time,
    d.was_deduplicated,
    d.all_source_systems
FROM stg.delivered_orders d
LEFT JOIN mart.dim_date dt
    ON CAST(d.created_at_ist AS DATE) = dt.date_key
LEFT JOIN mart.dim_hour_band hb
    ON EXTRACT(HOUR FROM d.created_at_ist)::INTEGER = hb.hour_ist
LEFT JOIN mart.dim_customers c
    ON d.customer_id = c.customer_id;

-- -----------------------------------------------------------------------------
-- 2. mart.fact_refunds
--    Grain  : 1 row per unique REFUND_EVENT (PK: refund_order_id)
--    Lineage: stg.refund_events LEFT JOIN mart.fact_orders (on original_order_id)
--    Decision #1 & #2:
--      - Attribute refunds to the ORIGINAL order's timestamp, date, hour band,
--        since_launch flag, and city for Q2, Q6, and Q9.
--      - Preserve the actual refund_created_at_ist timestamp separately.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.fact_refunds AS
SELECT
    r.refund_order_id,
    r.original_order_id,
    r.customer_id,
    r.store_id,
    r.rider_id,
    -- Actual refund event attributes (preserved separately)
    r.refund_created_at_ist,
    r.refund_created_at_utc,
    CAST(r.refund_created_at_ist AS DATE) AS refund_event_date,
    EXTRACT(HOUR FROM r.refund_created_at_ist)::INTEGER AS refund_event_hour_ist,
    r.city AS refund_event_city,
    r.refund_lag_hours,
    -- Original order attribution attributes (used in Q2, Q6, Q9)
    o.created_at_ist AS original_order_created_at_ist,
    o.order_date AS original_order_date,
    o.order_hour_ist AS original_order_hour_ist,
    o.week_num AS original_week_num,
    o.since_launch AS original_since_launch,
    o.hour_band AS original_hour_band,
    o.is_night AS original_is_night,
    o.day_night_band AS original_day_night_band,
    o.city AS original_city,
    o.experiment_group AS original_experiment_group,
    -- Financial amounts
    o.gmv AS original_order_gmv,
    o.discount AS original_order_discount,
    r.refund_gmv_signed,
    r.refund_gmv_abs,
    r.refund_ratio,
    (r.refund_ratio = 1.0) AS is_full_refund,
    (r.is_matched_refund AND o.order_id IS NOT NULL) AS is_matched_to_delivered_order
FROM stg.refund_events r
LEFT JOIN mart.fact_orders o
    ON r.original_order_id = o.order_id;

-- -----------------------------------------------------------------------------
-- 3. mart.fact_store_night_costs
--    Grain  : 1 row per eligible (night_enabled store_id x post-launch night_date)
--             Composite PK: (store_id, night_date)
--    Lineage: (mart.dim_stores WHERE night_enabled = TRUE)
--             CROSS JOIN (mart.dim_date WHERE is_night_eligible_date = TRUE)
--             LEFT JOIN aggregated night delivered orders
--             CROSS JOIN stg.cost_sheet (1-row config)
--    Note   : Built from the COMPLETE calendar, NOT from order dates alone.
--             Zero-order store-nights retain full ₹2,300 as unallocated_store_cost_inr.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.fact_store_night_costs AS
WITH night_calendar AS (
    SELECT
        s.store_id,
        s.city,
        d.date_key AS night_date,
        d.week_num,
        cs.night_store_cost_per_store_per_night_inr AS fixed_store_cost_inr
    FROM mart.dim_stores s
    CROSS JOIN mart.dim_date d
    CROSS JOIN stg.cost_sheet cs
    WHERE s.night_enabled = TRUE
      AND d.is_night_eligible_date = TRUE
),
night_order_counts AS (
    SELECT
        store_id,
        order_date AS night_date,
        COUNT(*) AS delivered_order_count,
        SUM(gmv) AS store_night_gmv
    FROM mart.fact_orders
    WHERE is_night = TRUE
      AND since_launch = TRUE
    GROUP BY store_id, order_date
)
SELECT
    nc.store_id,
    nc.city,
    nc.night_date,
    nc.week_num,
    COALESCE(no.delivered_order_count, 0) AS delivered_order_count,
    COALESCE(no.store_night_gmv, CAST(0 AS DECIMAL(14, 2))) AS store_night_gmv,
    (COALESCE(no.delivered_order_count, 0) > 0) AS has_orders,
    nc.fixed_store_cost_inr,
    CASE
        WHEN COALESCE(no.delivered_order_count, 0) > 0
            THEN nc.fixed_store_cost_inr
        ELSE CAST(0 AS DECIMAL(12, 2))
    END AS allocated_store_cost_inr,
    CASE
        WHEN COALESCE(no.delivered_order_count, 0) = 0
            THEN nc.fixed_store_cost_inr
        ELSE CAST(0 AS DECIMAL(12, 2))
    END AS unallocated_store_cost_inr,
    CASE
        WHEN COALESCE(no.delivered_order_count, 0) > 0
            THEN nc.fixed_store_cost_inr / no.delivered_order_count
        ELSE NULL
    END AS store_cost_per_order_inr
FROM night_calendar nc
LEFT JOIN night_order_counts no
    ON nc.store_id = no.store_id
    AND nc.night_date = no.night_date
ORDER BY nc.night_date, nc.store_id;
