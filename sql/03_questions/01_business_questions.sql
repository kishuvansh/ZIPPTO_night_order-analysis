-- =============================================================================
-- 01_business_questions.sql
-- Purpose : Reusable SQL answer table for Q1-Q11 in `mart.business_question_answers`.
--           Q12 customer-level source data is staged in mart.mart_customer_night_metrics;
--           full statistical experiment analysis is deferred to Milestone 4.
-- =============================================================================

CREATE OR REPLACE TABLE mart.business_question_answers AS

-- Q1: Total delivered orders after cleaning (all 16 weeks)
SELECT
    1 AS question_no,
    'How many delivered orders are there after cleaning (all 16 weeks)?' AS question,
    'SELECT COUNT(*) FROM mart.fact_orders;' AS sql_query,
    (SELECT CAST(COUNT(*) AS VARCHAR) FROM mart.fact_orders) AS result_value,
    '316,981 unique non-test DELIVERED orders (2026-08-03 to 2026-11-22 IST)' AS result_detail,
    'Excludes duplicate copies (3,702), test orders (900), cancelled orders (8,661), and -R refund events (10,005).' AS definition_notes

UNION ALL

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT
    2,
    'What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.',
    'SELECT city, ROUND(SUM(gmv), 2) AS gmv, ROUND(SUM(refund_gmv_abs), 2) AS refunds, ROUND(SUM(net_gmv), 2) AS net_gmv, RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rnk FROM mart.fact_order_economics WHERE since_launch = TRUE GROUP BY city ORDER BY rnk;',
    (
        SELECT string_agg(
            rnk || '. ' || city || ': INR ' || CAST(net_gmv AS VARCHAR),
            ' | ' ORDER BY rnk
        )
        FROM (
            SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv,
                   RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rnk
            FROM mart.fact_order_economics
            WHERE since_launch = TRUE
            GROUP BY city
        )
    ),
    'Total post-launch net GMV = INR ' || (SELECT CAST(ROUND(SUM(net_gmv), 2) AS VARCHAR) FROM mart.fact_order_economics WHERE since_launch = TRUE),
    'Delivered orders with created_at_ist >= 2026-09-28 00:00 IST. Refunds attributed to original order timestamp and city (Decision #1).'

UNION ALL

-- Q3: Share of orders since launch that are night orders (%)
SELECT
    3,
    'What share of orders since launch are night orders (%)?',
    'SELECT ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) FROM mart.fact_orders WHERE since_launch = TRUE;',
    (
        SELECT CAST(ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS VARCHAR) || '%'
        FROM mart.fact_orders WHERE since_launch = TRUE
    ),
    (
        SELECT CAST(SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS VARCHAR)
            || ' night / ' || CAST(COUNT(*) AS VARCHAR) || ' total post-launch delivered orders'
        FROM mart.fact_orders WHERE since_launch = TRUE
    ),
    'Denominator = all cleaned delivered orders placed on or after 2026-09-28 00:00 IST. Night = 00:00-03:59 IST.'

UNION ALL

-- Q4: AOV (GMV) of night and day orders since launch
SELECT
    4,
    'What is the average order value (GMV) of night orders and of day orders since launch?',
    'SELECT day_night_band, ROUND(AVG(gmv), 2) AS aov_gmv FROM mart.fact_orders WHERE since_launch = TRUE GROUP BY day_night_band ORDER BY day_night_band;',
    (
        SELECT string_agg(day_night_band || ': INR ' || CAST(aov AS VARCHAR), ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band, ROUND(SUM(gmv) / COUNT(*), 2) AS aov
            FROM mart.fact_orders WHERE since_launch = TRUE GROUP BY day_night_band
        )
    ),
    'Calculated as SUM(gross GMV) / COUNT(delivered orders) per band since 2026-09-28',
    'Uses pre-discount, pre-refund delivered GMV per questions.md ("average order value (GMV)").'

UNION ALL

-- Q5: On-time % (delivered <= promised_minutes) for night and day since launch
SELECT
    5,
    'What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?',
    'SELECT day_night_band, ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct FROM mart.fact_orders WHERE since_launch = TRUE GROUP BY day_night_band ORDER BY day_night_band;',
    (
        SELECT string_agg(day_night_band || ': ' || CAST(pct AS VARCHAR) || '%', ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band,
                   ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS pct
            FROM mart.fact_orders WHERE since_launch = TRUE GROUP BY day_night_band
        )
    ),
    (
        SELECT string_agg(day_night_band || ': ' || on_time || '/' || total, ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band,
                   CAST(SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS VARCHAR) AS on_time,
                   CAST(COUNT(*) AS VARCHAR) AS total
            FROM mart.fact_orders WHERE since_launch = TRUE GROUP BY day_night_band
        )
    ),
    'is_on_time = (delivered_minutes <= promised_minutes). Night promises 15 min; Day promises 10 min.'

UNION ALL

-- Q6: Contribution margin per order for night and day since launch (incl. idle store-nights)
SELECT
    6,
    'What is the contribution margin per order for night and for day orders since launch?',
    'WITH night_unalloc AS (SELECT SUM(unallocated_store_cost_inr) AS unalloc FROM mart.fact_store_night_costs) SELECT e.day_night_band, ROUND((SUM(e.contribution_margin_inr) - CASE WHEN e.day_night_band = ''Night'' THEN (SELECT unalloc FROM night_unalloc) ELSE 0 END) / COUNT(*), 2) AS cm_per_order FROM mart.fact_order_economics e WHERE e.since_launch = TRUE GROUP BY e.day_night_band;',
    (
        SELECT string_agg(day_night_band || ': INR ' || CAST(cm_per_ord AS VARCHAR), ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band,
                   ROUND(SUM(total_cm_inr) / SUM(delivered_orders), 2) AS cm_per_ord
            FROM mart.mart_city_hour_band_economics
            WHERE since_launch = TRUE
            GROUP BY day_night_band
        )
    ),
    (
        SELECT string_agg(day_night_band || ' total CM: INR ' || CAST(tot_cm AS VARCHAR), ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band, ROUND(SUM(total_cm_inr), 2) AS tot_cm
            FROM mart.mart_city_hour_band_economics
            WHERE since_launch = TRUE
            GROUP BY day_night_band
        )
    ),
    'Net revenue = 0.22*(GMV - discount - refund_gmv_abs) + delivery_fee. Minus rider cost (₹58 night / ₹34-42 day), packaging (₹7), and complete night store-night cost (₹2,300 * 16 stores * 56 nights = ₹2,060,800, incl. any zero-order store-nights).'

UNION ALL

-- Q7: City with most negative contribution margin per night order
SELECT
    7,
    'Which city has the most negative contribution margin per night order?',
    'SELECT city, cm_per_order_inr, total_cm_inr, delivered_orders FROM mart.mart_city_hour_band_economics WHERE since_launch = TRUE AND is_night = TRUE ORDER BY cm_per_order_inr ASC;',
    (
        SELECT city || ' (INR ' || CAST(cm_per_order_inr AS VARCHAR) || '/order)'
        FROM mart.mart_city_hour_band_economics
        WHERE since_launch = TRUE AND is_night = TRUE
        ORDER BY cm_per_order_inr ASC
        LIMIT 1
    ),
    (
        SELECT string_agg(city || ': INR ' || CAST(cm_per_order_inr AS VARCHAR), ' | ' ORDER BY cm_per_order_inr ASC)
        FROM mart.mart_city_hour_band_economics
        WHERE since_launch = TRUE AND is_night = TRUE
    ),
    'Includes allocated + unallocated night store-night costs per city divided by delivered night orders since 2026-09-28.'

UNION ALL

-- Q8: Night repeat rate (of customers with >=1 night order since launch, % placing >=2)
SELECT
    8,
    'What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?',
    'SELECT ROUND(100.0 * SUM(CASE WHEN is_repeat_night_customer THEN 1 ELSE 0 END) / COUNT(*), 2) FROM mart.mart_customer_night_metrics WHERE converted_night_post_launch = TRUE;',
    (
        SELECT CAST(ROUND(100.0 * SUM(CASE WHEN is_repeat_night_customer THEN 1 ELSE 0 END) / COUNT(*), 2) AS VARCHAR) || '%'
        FROM mart.mart_customer_night_metrics
        WHERE converted_night_post_launch = TRUE
    ),
    (
        SELECT CAST(SUM(CASE WHEN is_repeat_night_customer THEN 1 ELSE 0 END) AS VARCHAR)
            || ' repeat / ' || CAST(COUNT(*) AS VARCHAR) || ' night customers'
        FROM mart.mart_customer_night_metrics
        WHERE converted_night_post_launch = TRUE
    ),
    'Denominator = unique customers with >=1 cleaned delivered night order since 2026-09-28. Numerator = those with >=2.'

UNION ALL

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT
    9,
    'What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?',
    'SELECT day_night_band, ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS refund_rate_pct FROM mart.fact_order_economics WHERE since_launch = TRUE GROUP BY day_night_band ORDER BY day_night_band;',
    (
        SELECT string_agg(day_night_band || ': ' || CAST(rate AS VARCHAR) || '%', ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band, ROUND(100.0 * SUM(refund_gmv_abs) / SUM(gmv), 2) AS rate
            FROM mart.fact_order_economics WHERE since_launch = TRUE GROUP BY day_night_band
        )
    ),
    (
        SELECT string_agg(day_night_band || ': INR ' || CAST(ref_gmv AS VARCHAR) || ' / ' || CAST(tot_gmv AS VARCHAR), ' | ' ORDER BY day_night_band DESC)
        FROM (
            SELECT day_night_band,
                   ROUND(SUM(refund_gmv_abs), 2) AS ref_gmv,
                   ROUND(SUM(gmv), 2) AS tot_gmv
            FROM mart.fact_order_economics
            WHERE since_launch = TRUE
            GROUP BY day_night_band
        )
    ),
    'Refunds attributed to original order timestamp/band (Decision #1). Ratio = SUM(refund_gmv_abs) / SUM(gross delivered GMV).'

UNION ALL

-- Q10: Duplicate order rows removed
SELECT
    10,
    'How many duplicate order rows did you remove?',
    'SELECT SUM(raw_record_count - 1) FROM audit.duplicate_order_resolution WHERE resolution_decision = ''DEDUPLICATED_EQUIVALENT'';',
    (SELECT CAST(SUM(raw_record_count - 1) AS VARCHAR) FROM audit.duplicate_order_resolution WHERE resolution_decision = 'DEDUPLICATED_EQUIVALENT'),
    '3,562 base order dup copies + 123 refund dup copies + 17 test order dup copies = 3,702 total extra rows removed',
    'All 3,702 duplicate groups had 0 business-critical conflicts after UTC->IST timestamp and city standardisation.'

UNION ALL

-- Q11: Raw rows with timestamps stamped in UTC
SELECT
    11,
    'How many raw rows have timestamps stamped in UTC?',
    'SELECT COUNT(*) FROM stg.orders_standardized WHERE is_raw_utc = TRUE;',
    (SELECT CAST(COUNT(*) AS VARCHAR) FROM stg.orders_standardized WHERE is_raw_utc = TRUE),
    'All 102,224 raw legacy_pos rows end in Z (30.04% of 340,249 raw rows)',
    'After deduplication, 100,367 unique order events carry is_raw_utc = TRUE (converted UTC -> Asia/Kolkata).'

ORDER BY question_no;
