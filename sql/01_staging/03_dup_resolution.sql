-- =============================================================================
-- 03_dup_resolution.sql
-- Purpose : Post-standardisation duplicate analysis & deterministic resolution.
--           - Compares duplicate order_id groups AFTER timestamp & city norm.
--           - Checks all business-critical fields for conflicts.
--           - Quarantines conflicting duplicate groups OR unparseable/unmapped
--             records for manual review instead of silently discarding them.
--           - Retains deterministic representative + source provenance for
--             provably equivalent duplicate groups.
-- =============================================================================

-- 1. Analyse every order_id appearing more than once in stg.orders_standardized
CREATE OR REPLACE TABLE audit.duplicate_order_resolution AS
WITH dup_ids AS (
    SELECT order_id
    FROM stg.orders_standardized
    GROUP BY order_id
    HAVING COUNT(*) > 1
),
dup_rows AS (
    SELECT s.*
    FROM stg.orders_standardized s
    INNER JOIN dup_ids d ON s.order_id = d.order_id
),
group_stats AS (
    SELECT
        order_id,
        COUNT(*) AS raw_record_count,
        -- Distinct raw representations (for provenance reporting)
        string_agg(DISTINCT COALESCE(source_system, 'NULL'), ' | ' ORDER BY COALESCE(source_system, 'NULL')) AS all_source_systems,
        string_agg(DISTINCT COALESCE(city_raw, 'NULL'), ' | ' ORDER BY COALESCE(city_raw, 'NULL')) AS all_city_raw_values,
        string_agg(DISTINCT COALESCE(created_at_raw, 'NULL'), ' | ' ORDER BY COALESCE(created_at_raw, 'NULL')) AS all_created_at_raw_values,
        BOOL_OR(is_raw_utc) AS had_utc_copy,
        BOOL_OR(city_issue_type != 'CANONICAL') AS had_noncanonical_city_copy,

        -- Raw-level differences (NULL-safe via COALESCE sentinel)
        COUNT(DISTINCT COALESCE(city_raw, '<NULL>'))              > 1 AS raw_diff_city,
        COUNT(DISTINCT COALESCE(created_at_raw, '<NULL>'))        > 1 AS raw_diff_created_at,
        COUNT(DISTINCT COALESCE(source_system_raw, '<NULL>'))     > 1 AS raw_diff_source_system,
        COUNT(DISTINCT COALESCE(status_raw, '<NULL>'))            > 1 AS raw_diff_status,
        COUNT(DISTINCT COALESCE(gmv_raw, '<NULL>'))               > 1 AS raw_diff_gmv,
        COUNT(DISTINCT COALESCE(discount_raw, '<NULL>'))          > 1 AS raw_diff_discount,
        COUNT(DISTINCT COALESCE(delivery_fee_raw, '<NULL>'))      > 1 AS raw_diff_delivery_fee,
        COUNT(DISTINCT COALESCE(promo_code_raw, '<NULL>'))        > 1 AS raw_diff_promo_code,
        COUNT(DISTINCT COALESCE(promised_minutes_raw, '<NULL>'))  > 1 AS raw_diff_promised_min,
        COUNT(DISTINCT COALESCE(delivered_minutes_raw, '<NULL>')) > 1 AS raw_diff_delivered_min,
        COUNT(DISTINCT COALESCE(is_test_raw, '<NULL>'))           > 1 AS raw_diff_is_test,

        -- Post-standardisation business-critical field differences (NULL-safe)
        COUNT(DISTINCT COALESCE(customer_id, '<NULL>'))                                > 1 AS std_diff_customer_id,
        COUNT(DISTINCT COALESCE(store_id, '<NULL>'))                                   > 1 AS std_diff_store_id,
        COUNT(DISTINCT COALESCE(rider_id, '<NULL>'))                                   > 1 AS std_diff_rider_id,
        COUNT(DISTINCT COALESCE(city, '<NULL>'))                                       > 1 AS std_diff_city,
        COUNT(DISTINCT COALESCE(CAST(created_at_ist AS VARCHAR), '<NULL>'))            > 1 AS std_diff_created_at_ist,
        COUNT(DISTINCT COALESCE(status, '<NULL>'))                                     > 1 AS std_diff_status,
        COUNT(DISTINCT COALESCE(CAST(gmv AS VARCHAR), '<NULL>'))                       > 1 AS std_diff_gmv,
        COUNT(DISTINCT COALESCE(CAST(discount AS VARCHAR), '<NULL>'))                  > 1 AS std_diff_discount,
        COUNT(DISTINCT COALESCE(CAST(delivery_fee AS VARCHAR), '<NULL>'))              > 1 AS std_diff_delivery_fee,
        COUNT(DISTINCT COALESCE(promo_code, '<NULL>'))                                 > 1 AS std_diff_promo_code,
        COUNT(DISTINCT COALESCE(CAST(promised_minutes AS VARCHAR), '<NULL>'))          > 1 AS std_diff_promised_min,
        COUNT(DISTINCT COALESCE(CAST(delivered_minutes AS VARCHAR), '<NULL>'))         > 1 AS std_diff_delivered_min,
        COUNT(DISTINCT COALESCE(CAST(is_test AS VARCHAR), '<NULL>'))                   > 1 AS std_diff_is_test
    FROM dup_rows
    GROUP BY order_id
),
ranked AS (
    SELECT
        r.order_id,
        r.raw_row_num,
        r.source_system,
        r.city_raw,
        r.created_at_raw,
        ROW_NUMBER() OVER (
            PARTITION BY r.order_id
            ORDER BY
                -- Deterministic representative preference:
                -- 1) Primary 'app' system (native IST) over 'legacy_pos'
                CASE r.source_system WHEN 'app' THEN 1 WHEN 'legacy_pos' THEN 2 ELSE 3 END,
                -- 2) Canonical city spelling over messy spelling
                CASE WHEN r.city_issue_type = 'CANONICAL' THEN 1 ELSE 2 END,
                -- 3) Deterministic tie-breaker
                r.raw_row_num
        ) AS rep_rank
    FROM dup_rows r
),
chosen AS (
    SELECT
        order_id,
        raw_row_num AS representative_raw_row_num,
        source_system AS representative_source_system,
        city_raw AS representative_city_raw,
        created_at_raw AS representative_created_at_raw
    FROM ranked
    WHERE rep_rank = 1
),
formatted AS (
    SELECT
        g.order_id,
        g.raw_record_count,
        c.representative_raw_row_num,
        c.representative_source_system,
        c.representative_city_raw,
        c.representative_created_at_raw,
        g.all_source_systems,
        g.all_city_raw_values,
        g.all_created_at_raw_values,
        g.had_utc_copy,
        g.had_noncanonical_city_copy,
        NULLIF(concat_ws(', ',
            CASE WHEN g.raw_diff_city            THEN 'city' END,
            CASE WHEN g.raw_diff_created_at      THEN 'created_at' END,
            CASE WHEN g.raw_diff_source_system   THEN 'source_system' END,
            CASE WHEN g.raw_diff_status          THEN 'status' END,
            CASE WHEN g.raw_diff_gmv             THEN 'gmv' END,
            CASE WHEN g.raw_diff_discount        THEN 'discount' END,
            CASE WHEN g.raw_diff_delivery_fee    THEN 'delivery_fee' END,
            CASE WHEN g.raw_diff_promo_code      THEN 'promo_code' END,
            CASE WHEN g.raw_diff_promised_min    THEN 'promised_minutes' END,
            CASE WHEN g.raw_diff_delivered_min   THEN 'delivered_minutes' END,
            CASE WHEN g.raw_diff_is_test         THEN 'is_test' END
        ), '') AS raw_differing_fields,
        NULLIF(concat_ws(', ',
            CASE WHEN g.std_diff_customer_id     THEN 'customer_id' END,
            CASE WHEN g.std_diff_store_id        THEN 'store_id' END,
            CASE WHEN g.std_diff_rider_id        THEN 'rider_id' END,
            CASE WHEN g.std_diff_city            THEN 'city' END,
            CASE WHEN g.std_diff_created_at_ist  THEN 'created_at_ist' END,
            CASE WHEN g.std_diff_status          THEN 'status' END,
            CASE WHEN g.std_diff_gmv             THEN 'gmv' END,
            CASE WHEN g.std_diff_discount        THEN 'discount' END,
            CASE WHEN g.std_diff_delivery_fee    THEN 'delivery_fee' END,
            CASE WHEN g.std_diff_promo_code      THEN 'promo_code' END,
            CASE WHEN g.std_diff_promised_min    THEN 'promised_minutes' END,
            CASE WHEN g.std_diff_delivered_min   THEN 'delivered_minutes' END,
            CASE WHEN g.std_diff_is_test         THEN 'is_test' END
        ), '') AS std_differing_fields
    FROM group_stats g
    INNER JOIN chosen c ON g.order_id = c.order_id
)
SELECT
    order_id,
    raw_record_count,
    representative_raw_row_num,
    representative_source_system,
    representative_city_raw,
    representative_created_at_raw,
    all_source_systems,
    all_city_raw_values,
    all_created_at_raw_values,
    had_utc_copy,
    had_noncanonical_city_copy,
    COALESCE(raw_differing_fields, 'NONE (exact raw duplicate)') AS raw_differing_fields,
    COALESCE(std_differing_fields, 'NONE') AS std_differing_fields,
    CASE
        WHEN std_differing_fields IS NOT NULL THEN 'QUARANTINED_CONFLICT'
        ELSE 'DEDUPLICATED_EQUIVALENT'
    END AS resolution_decision,
    CASE
        WHEN std_differing_fields IS NOT NULL
            THEN 'Conflicting business-critical fields after standardisation: ' || std_differing_fields
        WHEN raw_differing_fields IS NULL
            THEN 'Exact full-row duplicate across all raw columns'
        ELSE 'All business-critical fields identical after timestamp/city standardisation; raw differences limited to ' || raw_differing_fields
    END AS resolution_reason
FROM formatted
ORDER BY order_id;

-- 2. Quarantine table (conflicts + unparseable timestamps + unmapped cities + parse errors)
CREATE OR REPLACE TABLE audit.quarantined_orders AS
SELECT
    s.*,
    NULLIF(concat_ws('; ',
        CASE WHEN d.resolution_decision = 'QUARANTINED_CONFLICT'
             THEN 'Conflicting duplicate group: ' || d.std_differing_fields END,
        CASE WHEN NOT s.is_timestamp_valid
             THEN 'Invalid/unparseable timestamp: ' || COALESCE(s.created_at_raw, 'NULL') END,
        CASE WHEN NOT s.is_city_mapped
             THEN 'Unmapped city value: ' || COALESCE(s.city_raw, 'NULL') END,
        CASE WHEN s.has_parse_error
             THEN 'Numeric or boolean parse error' END
    ), '') AS quarantine_reason
FROM stg.orders_standardized s
LEFT JOIN audit.duplicate_order_resolution d ON s.order_id = d.order_id
WHERE
    d.resolution_decision = 'QUARANTINED_CONFLICT'
    OR NOT s.is_timestamp_valid
    OR NOT s.is_city_mapped
    OR s.has_parse_error;

-- 3. Deduplicated staging table (excludes only quarantined rows and redundant proven-equivalent duplicates)
CREATE OR REPLACE TABLE stg.orders_deduplicated AS
WITH quarantined_ids AS (
    SELECT DISTINCT order_id FROM audit.quarantined_orders
),
ranked AS (
    SELECT
        s.*,
        ROW_NUMBER() OVER (
            PARTITION BY s.order_id
            ORDER BY
                CASE s.source_system WHEN 'app' THEN 1 WHEN 'legacy_pos' THEN 2 ELSE 3 END,
                CASE WHEN s.city_issue_type = 'CANONICAL' THEN 1 ELSE 2 END,
                s.raw_row_num
        ) AS rn
    FROM stg.orders_standardized s
    LEFT JOIN quarantined_ids q ON s.order_id = q.order_id
    WHERE q.order_id IS NULL
)
SELECT
    r.order_id,
    r.customer_id,
    r.store_id,
    r.rider_id,
    r.city_raw,
    r.city,
    r.city_issue_type,
    r.created_at_raw,
    r.created_at_ist,
    r.created_at_utc,
    r.timestamp_format,
    r.source_timezone,
    r.is_raw_utc,
    r.source_system,
    r.status,
    r.gmv,
    r.discount,
    r.delivery_fee,
    r.promo_code,
    r.promised_minutes,
    r.delivered_minutes,
    r.is_test,
    -- Provenance metadata
    COALESCE(d.raw_record_count, 1) AS duplicate_raw_count,
    (d.order_id IS NOT NULL) AS was_deduplicated,
    COALESCE(d.all_source_systems, r.source_system) AS all_source_systems,
    COALESCE(d.had_utc_copy, r.is_raw_utc) AS had_utc_copy,
    COALESCE(d.had_noncanonical_city_copy, r.city_issue_type != 'CANONICAL') AS had_noncanonical_city_copy,
    r.raw_row_num AS representative_raw_row_num
FROM ranked r
LEFT JOIN audit.duplicate_order_resolution d ON r.order_id = d.order_id
WHERE r.rn = 1;
