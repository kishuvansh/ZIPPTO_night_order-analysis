-- =============================================================================
-- 05_dq_validation.sql
-- Purpose : Produce automated data-quality validation checks, before-and-after
--           reconciliation, timestamp report, city report, and cross-table
--           city consistency checks inside the audit schema.
-- =============================================================================

-- 1. Timestamp standardisation report
CREATE OR REPLACE TABLE audit.timestamp_report AS
SELECT
    'raw_orders' AS stage,
    timestamp_format,
    source_timezone,
    source_system,
    is_raw_utc,
    COUNT(*) AS row_count,
    SUM(CASE WHEN is_timestamp_valid THEN 1 ELSE 0 END) AS valid_count,
    SUM(CASE WHEN NOT is_timestamp_valid THEN 1 ELSE 0 END) AS invalid_count,
    MIN(created_at_ist) AS min_created_at_ist,
    MAX(created_at_ist) AS max_created_at_ist
FROM stg.orders_standardized
GROUP BY 1, 2, 3, 4, 5
UNION ALL
SELECT
    'deduplicated_order_events' AS stage,
    timestamp_format,
    source_timezone,
    source_system,
    is_raw_utc,
    COUNT(*) AS row_count,
    COUNT(created_at_ist) AS valid_count,
    SUM(CASE WHEN created_at_ist IS NULL THEN 1 ELSE 0 END) AS invalid_count,
    MIN(created_at_ist) AS min_created_at_ist,
    MAX(created_at_ist) AS max_created_at_ist
FROM stg.order_events
GROUP BY 1, 2, 3, 4, 5
ORDER BY stage, timestamp_format, source_system;

-- 2. City standardisation report
CREATE OR REPLACE TABLE audit.city_report AS
SELECT
    city_raw,
    city AS canonical_city,
    city_issue_type,
    is_city_mapped,
    COUNT(*) AS raw_row_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 3) AS pct_of_raw_orders
FROM stg.orders_standardized
GROUP BY 1, 2, 3, 4
ORDER BY raw_row_count DESC;

-- 3. Cross-table city consistency check
CREATE OR REPLACE TABLE audit.cross_table_city_check AS
SELECT
    'orders vs stores (all non-test events)' AS comparison,
    COUNT(*) AS checked_rows,
    SUM(CASE WHEN o.city IS DISTINCT FROM s.city THEN 1 ELSE 0 END) AS mismatch_rows
FROM stg.order_events o
LEFT JOIN stg.stores s ON o.store_id = s.store_id
WHERE o.event_type != 'TEST_ORDER'
UNION ALL
SELECT
    'orders vs riders (all non-test events)',
    COUNT(*),
    SUM(CASE WHEN o.city IS DISTINCT FROM r.city THEN 1 ELSE 0 END)
FROM stg.order_events o
LEFT JOIN stg.riders r ON o.rider_id = r.rider_id
WHERE o.event_type != 'TEST_ORDER'
UNION ALL
SELECT
    'orders vs customers (all non-test events)',
    COUNT(*),
    SUM(CASE WHEN o.city IS DISTINCT FROM c.city THEN 1 ELSE 0 END)
FROM stg.order_events o
LEFT JOIN stg.customers c ON o.customer_id = c.customer_id
WHERE o.event_type != 'TEST_ORDER'
UNION ALL
SELECT
    'orders vs stores (test orders)',
    COUNT(*),
    SUM(CASE WHEN o.city IS DISTINCT FROM s.city THEN 1 ELSE 0 END)
FROM stg.test_orders o
LEFT JOIN stg.stores s ON o.store_id = s.store_id;

-- 4. Before-and-after reconciliation summary (explicitly distinguishes overlapping raw vs disjoint deduplicated counts)
CREATE OR REPLACE TABLE audit.reconciliation_summary AS
SELECT 1 AS sort_order, 'raw_orders' AS metric, 'Non-exclusive raw total' AS category,
       (SELECT COUNT(*) FROM raw.orders) AS row_count,
       'Total rows landed in raw.orders (unchanged from source)' AS notes
UNION ALL SELECT 2, 'raw_utc_timestamp_rows', 'Overlapping raw flag',
       (SELECT COUNT(*) FROM stg.orders_standardized WHERE is_raw_utc),
       'Raw rows ending in Z (legacy_pos), converted UTC -> Asia/Kolkata'
UNION ALL SELECT 3, 'raw_noncanonical_city_rows', 'Overlapping raw flag',
       (SELECT COUNT(*) FROM stg.orders_standardized WHERE city_issue_type != 'CANONICAL'),
       'Raw rows with alias, case, or trailing whitespace city value'
UNION ALL SELECT 4, 'raw_test_rows', 'Overlapping raw flag',
       (SELECT COUNT(*) FROM stg.orders_standardized WHERE is_test = TRUE),
       'Raw rows flagged is_test=True (includes duplicate test copies)'
UNION ALL SELECT 5, 'raw_refund_rows', 'Overlapping raw flag',
       (SELECT COUNT(*) FROM stg.orders_standardized WHERE status = 'REFUNDED' AND order_id LIKE '%-R'),
       'Raw refund rows (includes duplicate refund copies)'
UNION ALL SELECT 6, 'raw_cancelled_rows', 'Overlapping raw flag',
       (SELECT COUNT(*) FROM stg.orders_standardized WHERE status = 'CANCELLED'),
       'Raw cancelled rows (includes test & duplicate cancelled copies)'
UNION ALL SELECT 7, 'raw_delivered_rows', 'Overlapping raw flag',
       (SELECT COUNT(*) FROM stg.orders_standardized WHERE status = 'DELIVERED'),
       'Raw delivered rows (includes test & duplicate delivered copies)'
UNION ALL SELECT 8, 'duplicate_groups_resolved', 'Deduplication audit',
       (SELECT COUNT(*) FROM audit.duplicate_order_resolution WHERE resolution_decision = 'DEDUPLICATED_EQUIVALENT'),
       'Duplicate order_id groups proven equivalent after standardisation'
UNION ALL SELECT 9, 'duplicate_copies_removed', 'Disjoint deduction',
       (SELECT COALESCE(SUM(raw_record_count - 1), 0) FROM audit.duplicate_order_resolution WHERE resolution_decision = 'DEDUPLICATED_EQUIVALENT'),
       'Extra duplicate copies collapsed (raw total - unique events - quarantined)'
UNION ALL SELECT 10, 'quarantined_rows', 'Disjoint deduction',
       (SELECT COUNT(*) FROM audit.quarantined_orders),
       'Rows held in audit.quarantined_orders for manual review'
UNION ALL SELECT 11, 'unique_order_events', 'Disjoint staging total',
       (SELECT COUNT(*) FROM stg.order_events),
       'stg.order_events = delivered + cancelled + refund + test + unknown'
UNION ALL SELECT 12, 'stg_delivered_orders', 'Disjoint event class',
       (SELECT COUNT(*) FROM stg.delivered_orders),
       'Unique non-test DELIVERED orders'
UNION ALL SELECT 13, 'stg_cancelled_orders', 'Disjoint event class',
       (SELECT COUNT(*) FROM stg.cancelled_orders),
       'Unique non-test CANCELLED orders'
UNION ALL SELECT 14, 'stg_refund_events', 'Disjoint event class',
       (SELECT COUNT(*) FROM stg.refund_events),
       'Unique REFUNDED (-R) events linked to original orders'
UNION ALL SELECT 15, 'stg_test_orders', 'Disjoint event class',
       (SELECT COUNT(*) FROM stg.test_orders),
       'Unique is_test=True orders retained for audit'
UNION ALL SELECT 16, 'stg_unknown_classification', 'Disjoint event class',
       (SELECT COUNT(*) FROM stg.order_events WHERE event_type = 'UNKNOWN_CLASSIFICATION'),
       'Must be 0'
UNION ALL SELECT 17, 'reconciliation_diff', 'Invariant check (must be 0)',
       (SELECT COUNT(*) FROM raw.orders)
       - (SELECT COALESCE(SUM(raw_record_count - 1), 0) FROM audit.duplicate_order_resolution WHERE resolution_decision = 'DEDUPLICATED_EQUIVALENT')
       - (SELECT COUNT(*) FROM audit.quarantined_orders)
       - (SELECT COUNT(*) FROM stg.order_events),
       'raw_orders - duplicate_copies_removed - quarantined_rows - unique_order_events'
ORDER BY sort_order;

-- 5. Automated data-quality validation suite (zero failures expected)
CREATE OR REPLACE TABLE audit.dq_validation_results AS
WITH checks AS (
    -- Uniqueness checks
    SELECT 'duplicate_order_ids_after_dedup' AS check_name, 'orders' AS domain,
           (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM stg.orders_deduplicated) AS failing_rows, 0 AS expected_max
    UNION ALL SELECT 'duplicate_customer_ids', 'customers',
           (SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM stg.customers), 0
    UNION ALL SELECT 'duplicate_store_ids', 'stores',
           (SELECT COUNT(*) - COUNT(DISTINCT store_id) FROM stg.stores), 0
    UNION ALL SELECT 'duplicate_rider_ids', 'riders',
           (SELECT COUNT(*) - COUNT(DISTINCT rider_id) FROM stg.riders), 0
    UNION ALL SELECT 'duplicate_experiment_customer_ids', 'experiment',
           (SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM stg.experiment_assignment), 0
    -- Timestamps & cities
    UNION ALL SELECT 'invalid_or_missing_timestamps_raw_std', 'orders',
           (SELECT COUNT(*) FROM stg.orders_standardized WHERE NOT is_timestamp_valid), 0
    UNION ALL SELECT 'unmapped_cities_orders', 'orders',
           (SELECT COUNT(*) FROM stg.orders_standardized WHERE NOT is_city_mapped), 0
    UNION ALL SELECT 'unmapped_cities_customers', 'customers',
           (SELECT COUNT(*) FROM stg.customers WHERE NOT is_city_mapped), 0
    UNION ALL SELECT 'unmapped_cities_stores', 'stores',
           (SELECT COUNT(*) FROM stg.stores WHERE NOT is_city_mapped), 0
    UNION ALL SELECT 'unmapped_cities_riders', 'riders',
           (SELECT COUNT(*) FROM stg.riders WHERE NOT is_city_mapped), 0
    UNION ALL SELECT 'cross_table_city_mismatch_store', 'consistency',
           (SELECT COUNT(*) FROM stg.order_events o LEFT JOIN stg.stores s ON o.store_id = s.store_id WHERE o.event_type != 'TEST_ORDER' AND o.city IS DISTINCT FROM s.city), 0
    UNION ALL SELECT 'cross_table_city_mismatch_rider', 'consistency',
           (SELECT COUNT(*) FROM stg.order_events o LEFT JOIN stg.riders r ON o.rider_id = r.rider_id WHERE o.event_type != 'TEST_ORDER' AND o.city IS DISTINCT FROM r.city), 0
    UNION ALL SELECT 'cross_table_city_mismatch_customer', 'consistency',
           (SELECT COUNT(*) FROM stg.order_events o LEFT JOIN stg.customers c ON o.customer_id = c.customer_id WHERE o.event_type != 'TEST_ORDER' AND o.city IS DISTINCT FROM c.city), 0
    -- Referential integrity (non-test orders)
    UNION ALL SELECT 'orphan_customers_non_test', 'integrity',
           (SELECT COUNT(*) FROM stg.order_events o LEFT JOIN stg.customers c ON o.customer_id = c.customer_id WHERE o.event_type != 'TEST_ORDER' AND c.customer_id IS NULL), 0
    UNION ALL SELECT 'orphan_stores_all', 'integrity',
           (SELECT COUNT(*) FROM stg.order_events o LEFT JOIN stg.stores s ON o.store_id = s.store_id WHERE s.store_id IS NULL), 0
    UNION ALL SELECT 'orphan_riders_all', 'integrity',
           (SELECT COUNT(*) FROM stg.order_events o LEFT JOIN stg.riders r ON o.rider_id = r.rider_id WHERE r.rider_id IS NULL), 0
    UNION ALL SELECT 'invalid_experiment_groups', 'experiment',
           (SELECT COUNT(*) FROM stg.experiment_assignment WHERE NOT is_valid_group), 0
    UNION ALL SELECT 'customers_missing_experiment_assignment', 'experiment',
           (SELECT COUNT(*) FROM stg.customers c LEFT JOIN stg.experiment_assignment e ON c.customer_id = e.customer_id WHERE e.customer_id IS NULL), 0
    UNION ALL SELECT 'experiment_customers_missing_from_customers', 'experiment',
           (SELECT COUNT(*) FROM stg.experiment_assignment e LEFT JOIN stg.customers c ON e.customer_id = c.customer_id WHERE c.customer_id IS NULL), 0
    -- Supporting tables completeness
    UNION ALL SELECT 'rider_cost_missing_hours_0_to_23', 'costs',
           (SELECT 24 - COUNT(DISTINCT hour) FROM stg.cost_rider_by_hour WHERE hour BETWEEN 0 AND 23 AND rider_cost_per_order IS NOT NULL), 0
    UNION ALL SELECT 'invalid_customer_signup_dates', 'customers',
           (SELECT COUNT(*) FROM stg.customers WHERE NOT is_signup_date_valid), 0
    -- Classification & refunds
    UNION ALL SELECT 'unmatched_refund_events', 'refunds',
           (SELECT COUNT(*) FROM stg.refund_events WHERE NOT is_matched_refund), 0
    UNION ALL SELECT 'unknown_event_classifications', 'orders',
           (SELECT COUNT(*) FROM stg.order_events WHERE event_type = 'UNKNOWN_CLASSIFICATION'), 0
    UNION ALL SELECT 'unexpected_status_values', 'orders',
           (SELECT COUNT(*) FROM stg.orders_standardized WHERE status NOT IN ('DELIVERED', 'CANCELLED', 'REFUNDED')), 0
    UNION ALL SELECT 'refund_status_without_dash_r', 'refunds',
           (SELECT COUNT(*) FROM stg.orders_standardized WHERE status = 'REFUNDED' AND order_id NOT LIKE '%-R'), 0
    UNION ALL SELECT 'dash_r_without_refund_status', 'refunds',
           (SELECT COUNT(*) FROM stg.orders_standardized WHERE order_id LIKE '%-R' AND status != 'REFUNDED'), 0
    -- Delivered order & numeric validity
    UNION ALL SELECT 'missing_delivered_minutes_on_delivered', 'orders',
           (SELECT COUNT(*) FROM stg.delivered_orders WHERE delivered_minutes IS NULL), 0
    UNION ALL SELECT 'non_positive_delivered_minutes', 'orders',
           (SELECT COUNT(*) FROM stg.delivered_orders WHERE delivered_minutes <= 0), 0
    UNION ALL SELECT 'non_positive_gmv_on_delivered', 'numerics',
           (SELECT COUNT(*) FROM stg.delivered_orders WHERE gmv <= 0), 0
    UNION ALL SELECT 'non_negative_gmv_on_refunds', 'numerics',
           (SELECT COUNT(*) FROM stg.refund_events WHERE refund_gmv_signed >= 0), 0
    UNION ALL SELECT 'negative_discount_or_fee_non_test', 'numerics',
           (SELECT COUNT(*) FROM stg.order_events WHERE event_type != 'TEST_ORDER' AND (discount < 0 OR delivery_fee < 0)), 0
    UNION ALL SELECT 'discount_exceeds_gmv_delivered', 'numerics',
           (SELECT COUNT(*) FROM stg.delivered_orders WHERE discount > gmv), 0
    UNION ALL SELECT 'numeric_or_bool_parse_errors', 'numerics',
           (SELECT COUNT(*) FROM stg.orders_standardized WHERE has_parse_error), 0
    UNION ALL SELECT 'quarantined_rows_review_needed', 'quarantine',
           (SELECT COUNT(*) FROM audit.quarantined_orders), 0
    UNION ALL SELECT 'reconciliation_balance_mismatch', 'reconciliation',
           (SELECT ABS(row_count) FROM audit.reconciliation_summary WHERE metric = 'reconciliation_diff'), 0
    UNION ALL SELECT 'raw_vs_stg_exact_sum_check', 'reconciliation',
           (SELECT ABS(
               (SELECT COUNT(*) FROM stg.delivered_orders)
               + (SELECT COUNT(*) FROM stg.cancelled_orders)
               + (SELECT COUNT(*) FROM stg.refund_events)
               + (SELECT COUNT(*) FROM stg.test_orders)
               - (SELECT COUNT(*) FROM stg.order_events)
           )), 0
)
SELECT
    check_name,
    domain,
    failing_rows,
    expected_max,
    CASE WHEN failing_rows <= expected_max THEN 'PASS' ELSE 'FAIL' END AS status
FROM checks
ORDER BY domain, check_name;
