-- =============================================================================
-- 04_stg_order_events.sql
-- Purpose : Classify deduplicated order_id records into distinct event types:
--           - DELIVERED_ORDER   (non-test base order, status = DELIVERED)
--           - CANCELLED_ORDER   (non-test base order, status = CANCELLED)
--           - REFUND_EVENT      (verified status = REFUNDED + '-R' suffix)
--           - TEST_ORDER        (is_test = TRUE, retained for audit)
--           Creates dedicated staging tables for each category while linking
--           refund events back to their original order_id.
-- =============================================================================

-- 1. Unified classified order events
CREATE OR REPLACE TABLE stg.order_events AS
WITH base_ids AS (
    SELECT order_id
    FROM stg.orders_deduplicated
    WHERE NOT (status = 'REFUNDED' AND order_id LIKE '%-R')
),
classified AS (
    SELECT
        o.*,
        -- Verify '-R' strictly alongside status = 'REFUNDED'
        (o.status = 'REFUNDED' AND o.order_id LIKE '%-R') AS is_refund_event,
        CASE
            WHEN o.status = 'REFUNDED' AND o.order_id LIKE '%-R'
                THEN LEFT(o.order_id, LENGTH(o.order_id) - 2)
            ELSE o.order_id
        END AS original_order_id,
        CASE
            WHEN o.status = 'REFUNDED' AND o.order_id LIKE '%-R'
                THEN o.order_id
            ELSE NULL
        END AS refund_order_id,
        CASE
            WHEN o.is_test = TRUE THEN 'TEST_ORDER'
            WHEN o.status = 'REFUNDED' AND o.order_id LIKE '%-R' THEN 'REFUND_EVENT'
            WHEN o.status = 'DELIVERED' AND o.order_id NOT LIKE '%-R' THEN 'DELIVERED_ORDER'
            WHEN o.status = 'CANCELLED' AND o.order_id NOT LIKE '%-R' THEN 'CANCELLED_ORDER'
            ELSE 'UNKNOWN_CLASSIFICATION'
        END AS event_type
    FROM stg.orders_deduplicated o
)
SELECT
    c.order_id,
    c.original_order_id,
    c.refund_order_id,
    c.event_type,
    c.is_refund_event,
    CASE
        WHEN c.is_refund_event THEN (b.order_id IS NOT NULL)
        ELSE NULL
    END AS is_matched_refund,
    c.customer_id,
    c.store_id,
    c.rider_id,
    c.city_raw,
    c.city,
    c.city_issue_type,
    c.created_at_raw,
    c.created_at_ist,
    c.created_at_utc,
    c.timestamp_format,
    c.source_timezone,
    c.is_raw_utc,
    c.source_system,
    c.status,
    c.gmv,
    c.discount,
    c.delivery_fee,
    c.promo_code,
    c.promised_minutes,
    c.delivered_minutes,
    c.is_test,
    c.duplicate_raw_count,
    c.was_deduplicated,
    c.all_source_systems,
    c.had_utc_copy,
    c.had_noncanonical_city_copy,
    c.representative_raw_row_num
FROM classified c
LEFT JOIN base_ids b
    ON c.original_order_id = b.order_id;

-- 2. Dedicated staging table: Delivered non-test orders
CREATE OR REPLACE TABLE stg.delivered_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city_raw,
    city,
    created_at_raw,
    created_at_ist,
    created_at_utc,
    timestamp_format,
    source_timezone,
    is_raw_utc,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    duplicate_raw_count,
    was_deduplicated,
    all_source_systems,
    had_utc_copy,
    had_noncanonical_city_copy
FROM stg.order_events
WHERE event_type = 'DELIVERED_ORDER';

-- 3. Dedicated staging table: Cancelled non-test orders
CREATE OR REPLACE TABLE stg.cancelled_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city_raw,
    city,
    created_at_raw,
    created_at_ist,
    created_at_utc,
    timestamp_format,
    source_timezone,
    is_raw_utc,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    duplicate_raw_count,
    was_deduplicated,
    all_source_systems,
    had_utc_copy,
    had_noncanonical_city_copy
FROM stg.order_events
WHERE event_type = 'CANCELLED_ORDER';

-- 4. Dedicated staging table: Refund events linked to original orders
CREATE OR REPLACE TABLE stg.refund_events AS
SELECT
    r.refund_order_id,
    r.original_order_id,
    r.is_matched_refund,
    r.customer_id,
    r.store_id,
    r.rider_id,
    r.city_raw,
    r.city,
    r.created_at_raw AS refund_created_at_raw,
    r.created_at_ist AS refund_created_at_ist,
    r.created_at_utc AS refund_created_at_utc,
    r.timestamp_format,
    r.source_timezone,
    r.is_raw_utc,
    r.source_system,
    r.status,
    r.gmv AS refund_gmv_signed,
    ABS(r.gmv) AS refund_gmv_abs,
    r.discount AS refund_discount,
    r.delivery_fee AS refund_delivery_fee,
    -- Linked original-order attributes (so refunds can align to order date/hour downstream)
    orig.created_at_ist AS original_order_created_at_ist,
    orig.status AS original_order_status,
    orig.gmv AS original_order_gmv,
    ROUND(epoch(r.created_at_ist - orig.created_at_ist) / 3600.0, 2) AS refund_lag_hours,
    CASE
        WHEN orig.gmv IS NOT NULL AND orig.gmv > 0
            THEN ROUND(ABS(r.gmv) / orig.gmv, 4)
        ELSE NULL
    END AS refund_ratio,
    r.duplicate_raw_count,
    r.was_deduplicated,
    r.all_source_systems
FROM stg.order_events r
LEFT JOIN stg.order_events orig
    ON r.original_order_id = orig.order_id
    AND orig.is_refund_event = FALSE
WHERE r.event_type = 'REFUND_EVENT';

-- 5. Dedicated staging table: Test orders (retained for audit)
CREATE OR REPLACE TABLE stg.test_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city_raw,
    city,
    created_at_raw,
    created_at_ist,
    created_at_utc,
    timestamp_format,
    source_timezone,
    is_raw_utc,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test,
    duplicate_raw_count,
    was_deduplicated,
    all_source_systems
FROM stg.order_events
WHERE event_type = 'TEST_ORDER';
