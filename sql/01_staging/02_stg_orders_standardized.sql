-- =============================================================================
-- 02_stg_orders_standardized.sql
-- Purpose : Row-level standardisation of raw.orders WITHOUT deduplication or
--           row removal. Preserves all original raw strings and records
--           timestamp format/TZ provenance, city mapping diagnostics, and safe
--           numeric/boolean parse flags.
-- =============================================================================

CREATE OR REPLACE TABLE stg.orders_standardized AS
WITH numbered AS (
    SELECT
        ROW_NUMBER() OVER (
            ORDER BY order_id, created_at, source_system, city
        ) AS raw_row_num,
        order_id,
        customer_id,
        store_id,
        rider_id,
        city,
        created_at,
        source_system,
        status,
        gmv,
        discount,
        delivery_fee,
        promo_code,
        promised_minutes,
        delivered_minutes,
        is_test
    FROM raw.orders
),
parsed AS (
    SELECT
        raw_row_num,
        TRIM(order_id) AS order_id,
        order_id AS order_id_raw,
        TRIM(customer_id) AS customer_id,
        TRIM(store_id) AS store_id,
        TRIM(rider_id) AS rider_id,

        -- Original values preserved verbatim
        city AS city_raw,
        created_at AS created_at_raw,
        source_system AS source_system_raw,
        status AS status_raw,
        gmv AS gmv_raw,
        discount AS discount_raw,
        delivery_fee AS delivery_fee_raw,
        promo_code AS promo_code_raw,
        promised_minutes AS promised_minutes_raw,
        delivered_minutes AS delivered_minutes_raw,
        is_test AS is_test_raw,

        -- Canonical city mapping (never silently assigns unknown cities)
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

        -- Timestamp format classification
        CASE
            WHEN created_at IS NULL THEN 'NULL'
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$')
                THEN 'ISO_UTC_Z'
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?[+-][0-9]{2}:?[0-9]{2}$')
                THEN 'EXPLICIT_OFFSET'
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?$')
                THEN 'NAIVE_SPACE_IST'
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?$')
                THEN 'NAIVE_ISO_IST'
            ELSE 'UNPARSEABLE'
        END AS timestamp_format,

        -- Session-TZ-independent conversion to Asia/Kolkata wall-clock TIMESTAMP
        CASE
            WHEN created_at IS NULL THEN NULL
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$')
                THEN TRY_CAST(created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata'
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?[+-][0-9]{2}:?[0-9]{2}$')
                THEN TRY_CAST(created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata'
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?$')
                THEN TRY_CAST(created_at AS TIMESTAMP)
            ELSE NULL
        END AS created_at_ist,

        -- Exact instant as TIMESTAMPTZ
        CASE
            WHEN created_at IS NULL THEN NULL
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$')
                THEN TRY_CAST(created_at AS TIMESTAMPTZ)
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?[+-][0-9]{2}:?[0-9]{2}$')
                THEN TRY_CAST(created_at AS TIMESTAMPTZ)
            WHEN regexp_matches(created_at, '^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?$')
                THEN timezone('Asia/Kolkata', TRY_CAST(created_at AS TIMESTAMP))
            ELSE NULL
        END AS created_at_utc,

        -- Standardised text & typed numeric/boolean fields
        LOWER(TRIM(source_system)) AS source_system,
        UPPER(TRIM(status)) AS status,
        TRY_CAST(gmv AS DECIMAL(12, 2)) AS gmv,
        TRY_CAST(discount AS DECIMAL(12, 2)) AS discount,
        TRY_CAST(delivery_fee AS DECIMAL(12, 2)) AS delivery_fee,
        CASE
            WHEN promo_code IS NULL OR TRIM(promo_code) = '' THEN NULL
            ELSE UPPER(TRIM(promo_code))
        END AS promo_code,
        TRY_CAST(promised_minutes AS INTEGER) AS promised_minutes,
        TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
        CASE LOWER(TRIM(is_test))
            WHEN 'true'  THEN TRUE
            WHEN 'false' THEN FALSE
            ELSE NULL
        END AS is_test
    FROM numbered
)
SELECT
    raw_row_num,
    order_id,
    order_id_raw,
    customer_id,
    store_id,
    rider_id,

    -- City fields + diagnostics
    city_raw,
    city,
    (city IS NOT NULL) AS is_city_mapped,
    CASE
        WHEN city_raw IS NULL THEN 'NULL'
        WHEN city IS NULL THEN 'UNMAPPED'
        WHEN city_raw = city THEN 'CANONICAL'
        WHEN TRIM(city_raw) = city THEN 'WHITESPACE_ONLY'
        WHEN LOWER(city_raw) = LOWER(city) AND city_raw = TRIM(city_raw) THEN 'CASE_ONLY'
        WHEN LOWER(TRIM(city_raw)) = LOWER(city) AND city_raw != TRIM(city_raw) THEN 'CASE_AND_WHITESPACE'
        ELSE 'ALIAS_ABBREVIATION'
    END AS city_issue_type,

    -- Timestamp fields + provenance
    created_at_raw,
    created_at_ist,
    created_at_utc,
    timestamp_format,
    CASE timestamp_format
        WHEN 'ISO_UTC_Z'       THEN 'UTC'
        WHEN 'EXPLICIT_OFFSET' THEN 'EXPLICIT_OFFSET'
        WHEN 'NAIVE_SPACE_IST' THEN 'IST_ASSUMED'
        WHEN 'NAIVE_ISO_IST'   THEN 'IST_ASSUMED'
        ELSE 'UNKNOWN'
    END AS source_timezone,
    (timestamp_format = 'ISO_UTC_Z') AS is_raw_utc,
    (created_at_ist IS NOT NULL) AS is_timestamp_valid,

    -- Core standardised attributes
    source_system_raw,
    source_system,
    status_raw,
    status,
    gmv_raw,
    gmv,
    discount_raw,
    discount,
    delivery_fee_raw,
    delivery_fee,
    promo_code_raw,
    promo_code,
    promised_minutes_raw,
    promised_minutes,
    delivered_minutes_raw,
    delivered_minutes,
    is_test_raw,
    is_test,

    -- Parse-integrity flag (strict check against unexpected values)
    (
        (gmv_raw IS NOT NULL AND gmv IS NULL)
        OR (discount_raw IS NOT NULL AND discount IS NULL)
        OR (delivery_fee_raw IS NOT NULL AND delivery_fee IS NULL)
        OR (promised_minutes_raw IS NOT NULL AND promised_minutes IS NULL)
        OR (delivered_minutes_raw IS NOT NULL AND delivered_minutes IS NULL)
        OR (is_test_raw IS NOT NULL AND is_test IS NULL)
    ) AS has_parse_error
FROM parsed;
