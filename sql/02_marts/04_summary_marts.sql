-- =============================================================================
-- 04_summary_marts.sql
-- Purpose : Build aggregated analytical marts for unit economics, city/weekly
--           performance, and customer-level night & experiment source data (Q12).
--           All night summaries explicitly include UNALLOCATED (zero-order)
--           store-night costs so total CM always reconciles.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. mart.mart_customer_night_metrics (Q8 & Q12 customer-level source mart)
--    Grain  : 1 row per assigned customer (PK: customer_id, 42,000 rows)
--             Includes zero-order assigned users for valid conversion denominators.
--    Note   : Full statistical A/B readout is deferred to Milestone 4.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.mart_customer_night_metrics AS
WITH pre_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_launch_orders,
        SUM(gmv) AS pre_launch_gmv,
        SUM(net_gmv) AS pre_launch_net_gmv,
        SUM(contribution_margin_inr) AS pre_launch_cm_inr
    FROM mart.fact_order_economics
    WHERE since_launch = FALSE
    GROUP BY customer_id
),
post_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS post_launch_total_orders,
        SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS post_launch_night_orders,
        SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS post_launch_day_orders,
        SUM(gmv) AS post_launch_total_gmv,
        SUM(CASE WHEN is_night THEN gmv ELSE 0 END) AS post_launch_night_gmv,
        SUM(CASE WHEN NOT is_night THEN gmv ELSE 0 END) AS post_launch_day_gmv,
        SUM(net_gmv) AS post_launch_total_net_gmv,
        SUM(CASE WHEN is_night THEN net_gmv ELSE 0 END) AS post_launch_night_net_gmv,
        SUM(discount) AS post_launch_total_discount,
        SUM(CASE WHEN is_night THEN discount ELSE 0 END) AS post_launch_night_discount,
        SUM(delivery_fee) AS post_launch_total_delivery_fee,
        SUM(CASE WHEN is_night THEN delivery_fee ELSE 0 END) AS post_launch_night_delivery_fee,
        SUM(contribution_margin_inr) AS post_launch_total_cm_inr,
        SUM(CASE WHEN is_night THEN contribution_margin_inr ELSE 0 END) AS post_launch_night_cm_inr,
        SUM(CASE WHEN NOT is_night THEN contribution_margin_inr ELSE 0 END) AS post_launch_day_cm_inr,
        SUM(CASE WHEN is_night THEN contribution_margin_pre_store_inr ELSE 0 END) AS post_launch_night_cm_pre_store_inr,
        MIN(CASE WHEN is_night THEN order_date END) AS first_night_order_date,
        MAX(CASE WHEN is_night THEN order_date END) AS last_night_order_date
    FROM mart.fact_order_economics
    WHERE since_launch = TRUE
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.city,
    c.signup_date,
    c.experiment_group,
    c.experiment_assigned_at,
    c.signed_up_before_launch,
    COALESCE(pre.pre_launch_orders, 0) AS pre_launch_orders,
    COALESCE(pre.pre_launch_gmv, 0.0) AS pre_launch_gmv,
    COALESCE(pre.pre_launch_net_gmv, 0.0) AS pre_launch_net_gmv,
    COALESCE(pre.pre_launch_cm_inr, 0.0) AS pre_launch_cm_inr,
    COALESCE(post.post_launch_total_orders, 0) AS post_launch_total_orders,
    COALESCE(post.post_launch_night_orders, 0) AS post_launch_night_orders,
    COALESCE(post.post_launch_day_orders, 0) AS post_launch_day_orders,
    (COALESCE(post.post_launch_total_orders, 0) > 0) AS converted_any_post_launch,
    (COALESCE(post.post_launch_night_orders, 0) > 0) AS converted_night_post_launch,
    (COALESCE(post.post_launch_night_orders, 0) >= 2) AS is_repeat_night_customer,
    COALESCE(post.post_launch_total_gmv, 0.0) AS post_launch_total_gmv,
    COALESCE(post.post_launch_night_gmv, 0.0) AS post_launch_night_gmv,
    COALESCE(post.post_launch_day_gmv, 0.0) AS post_launch_day_gmv,
    COALESCE(post.post_launch_total_net_gmv, 0.0) AS post_launch_total_net_gmv,
    COALESCE(post.post_launch_night_net_gmv, 0.0) AS post_launch_night_net_gmv,
    COALESCE(post.post_launch_total_discount, 0.0) AS post_launch_total_discount,
    COALESCE(post.post_launch_night_discount, 0.0) AS post_launch_night_discount,
    COALESCE(post.post_launch_total_delivery_fee, 0.0) AS post_launch_total_delivery_fee,
    COALESCE(post.post_launch_night_delivery_fee, 0.0) AS post_launch_night_delivery_fee,
    COALESCE(post.post_launch_total_cm_inr, 0.0) AS post_launch_total_cm_inr,
    COALESCE(post.post_launch_night_cm_inr, 0.0) AS post_launch_night_cm_inr,
    COALESCE(post.post_launch_day_cm_inr, 0.0) AS post_launch_day_cm_inr,
    COALESCE(post.post_launch_night_cm_pre_store_inr, 0.0) AS post_launch_night_cm_pre_store_inr,
    post.first_night_order_date,
    post.last_night_order_date
FROM mart.dim_customers c
LEFT JOIN pre_orders pre
    ON c.customer_id = pre.customer_id
LEFT JOIN post_orders post
    ON c.customer_id = post.customer_id
ORDER BY c.customer_id;

-- -----------------------------------------------------------------------------
-- 2. mart.mart_city_hour_band_economics
--    Grain : 1 row per (since_launch x city x day_night_band)
--    Note  : Joins unallocated night store-night costs at city level so idle
--            store-nights are included in total_store_cost_inr and total_cm_inr.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.mart_city_hour_band_economics AS
WITH order_agg AS (
    SELECT
        since_launch,
        city,
        is_night,
        day_night_band,
        COUNT(*) AS delivered_orders,
        COUNT(DISTINCT customer_id) AS unique_customers,
        SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
        SUM(gmv) AS gmv,
        SUM(refund_gmv_abs) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(gross_margin_before_refund_inr) AS gross_margin_before_refund_inr,
        SUM(refund_margin_reversal_inr) AS refund_margin_reversal_inr,
        SUM(net_revenue_inr) AS net_revenue_inr,
        SUM(rider_cost_inr) AS rider_cost_inr,
        SUM(packaging_cost_inr) AS packaging_cost_inr,
        SUM(allocated_store_cost_inr) AS allocated_store_cost_inr,
        SUM(contribution_margin_pre_store_inr) AS cm_pre_store_inr,
        SUM(contribution_margin_inr) AS cm_after_allocated_store_inr,
        SUM(contribution_margin_ex_refund_inr) AS cm_ex_refund_inr,
        SUM(contribution_margin_prorated_disc_inr) AS cm_prorated_disc_inr
    FROM mart.fact_order_economics
    GROUP BY 1, 2, 3, 4
),
unalloc_city AS (
    SELECT
        TRUE AS since_launch,
        city,
        TRUE AS is_night,
        SUM(unallocated_store_cost_inr) AS unallocated_store_cost_inr,
        SUM(fixed_store_cost_inr) AS total_fixed_store_cost_inr,
        COUNT(*) AS eligible_store_nights,
        SUM(CASE WHEN NOT has_orders THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM mart.fact_store_night_costs
    GROUP BY city
)
SELECT
    o.since_launch,
    o.city,
    o.is_night,
    o.day_night_band,
    o.delivered_orders,
    o.unique_customers,
    ROUND(o.on_time_orders * 100.0 / NULLIF(o.delivered_orders, 0), 2) AS on_time_pct,
    ROUND(o.gmv, 2) AS gmv,
    ROUND(o.refund_gmv, 2) AS refund_gmv,
    ROUND(o.net_gmv, 2) AS net_gmv,
    ROUND(o.refund_gmv * 100.0 / NULLIF(o.gmv, 0), 2) AS refund_rate_pct,
    ROUND(o.gmv / NULLIF(o.delivered_orders, 0), 2) AS aov_inr,
    ROUND(o.discount, 2) AS discount,
    ROUND(o.delivery_fee, 2) AS delivery_fee,
    ROUND(o.gross_margin_before_refund_inr, 2) AS gross_margin_before_refund_inr,
    ROUND(o.refund_margin_reversal_inr, 2) AS refund_margin_reversal_inr,
    ROUND(o.net_revenue_inr, 2) AS net_revenue_inr,
    ROUND(o.rider_cost_inr, 2) AS rider_cost_inr,
    ROUND(o.packaging_cost_inr, 2) AS packaging_cost_inr,
    ROUND(o.allocated_store_cost_inr, 2) AS allocated_store_cost_inr,
    ROUND(COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS unallocated_store_cost_inr,
    ROUND(o.allocated_store_cost_inr + COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS total_store_cost_inr,
    COALESCE(u.eligible_store_nights, 0) AS eligible_store_nights,
    COALESCE(u.zero_order_store_nights, 0) AS zero_order_store_nights,
    ROUND(o.cm_pre_store_inr, 2) AS cm_pre_store_inr,
    ROUND(o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS total_cm_inr,
    ROUND((o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) / NULLIF(o.delivered_orders, 0), 2) AS cm_per_order_inr,
    ROUND((o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) * 100.0 / NULLIF(o.net_revenue_inr, 0), 2) AS cm_pct_of_net_rev,
    ROUND((o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) * 100.0 / NULLIF(o.gmv, 0), 2) AS cm_pct_of_gmv,
    -- Sensitivities (per order)
    ROUND((o.cm_ex_refund_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) / NULLIF(o.delivered_orders, 0), 2) AS cm_per_order_ex_refund_inr,
    ROUND((o.cm_prorated_disc_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) / NULLIF(o.delivered_orders, 0), 2) AS cm_per_order_prorated_disc_inr
FROM order_agg o
LEFT JOIN unalloc_city u
    ON o.since_launch = u.since_launch
    AND o.city = u.city
    AND o.is_night = u.is_night
ORDER BY o.since_launch, o.is_night, o.city;

-- -----------------------------------------------------------------------------
-- 3. mart.mart_unit_economics_by_hour_band
--    Grain : 1 row per (since_launch x hour_band)
--    Note  : Fine-grained breakdown across Night (00-03), Morning (06-11),
--            Afternoon (12-16), Evening (17-21), Late Evening (22-23).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.mart_unit_economics_by_hour_band AS
WITH order_agg AS (
    SELECT
        since_launch,
        hour_band,
        hour_band_sort,
        is_night,
        COUNT(*) AS delivered_orders,
        SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
        SUM(gmv) AS gmv,
        SUM(refund_gmv_abs) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(net_revenue_inr) AS net_revenue_inr,
        SUM(rider_cost_inr) AS rider_cost_inr,
        SUM(packaging_cost_inr) AS packaging_cost_inr,
        SUM(allocated_store_cost_inr) AS allocated_store_cost_inr,
        SUM(contribution_margin_pre_store_inr) AS cm_pre_store_inr,
        SUM(contribution_margin_inr) AS cm_after_allocated_store_inr
    FROM mart.fact_order_economics
    GROUP BY 1, 2, 3, 4
),
unalloc_night AS (
    SELECT
        TRUE AS since_launch,
        TRUE AS is_night,
        SUM(unallocated_store_cost_inr) AS unallocated_store_cost_inr
    FROM mart.fact_store_night_costs
)
SELECT
    o.since_launch,
    o.hour_band,
    o.is_night,
    o.delivered_orders,
    ROUND(o.on_time_orders * 100.0 / NULLIF(o.delivered_orders, 0), 2) AS on_time_pct,
    ROUND(o.gmv / NULLIF(o.delivered_orders, 0), 2) AS aov_inr,
    ROUND(o.net_revenue_inr / NULLIF(o.delivered_orders, 0), 2) AS net_revenue_per_order_inr,
    ROUND(o.rider_cost_inr / NULLIF(o.delivered_orders, 0), 2) AS rider_cost_per_order_inr,
    ROUND(o.packaging_cost_inr / NULLIF(o.delivered_orders, 0), 2) AS packaging_cost_per_order_inr,
    ROUND((o.allocated_store_cost_inr + COALESCE(u.unallocated_store_cost_inr, 0.0)) / NULLIF(o.delivered_orders, 0), 2) AS store_cost_per_order_inr,
    ROUND(o.cm_pre_store_inr / NULLIF(o.delivered_orders, 0), 2) AS cm_pre_store_per_order_inr,
    ROUND((o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) / NULLIF(o.delivered_orders, 0), 2) AS cm_per_order_inr,
    ROUND(o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS total_cm_inr
FROM order_agg o
LEFT JOIN unalloc_night u
    ON o.since_launch = u.since_launch
    AND o.is_night = u.is_night
ORDER BY o.since_launch, o.hour_band_sort;

-- -----------------------------------------------------------------------------
-- 4. mart.mart_weekly_city_performance
--    Grain : 1 row per (week_num x city x day_night_band)
--    Note  : Supports weekly trend charts, city drill-down & novelty monitoring.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.mart_weekly_city_performance AS
WITH order_agg AS (
    SELECT
        week_num,
        since_launch,
        city,
        is_night,
        day_night_band,
        MIN(order_date) AS week_start_date,
        MAX(order_date) AS week_end_date,
        COUNT(*) AS delivered_orders,
        COUNT(DISTINCT customer_id) AS unique_customers,
        SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
        SUM(gmv) AS gmv,
        SUM(refund_gmv_abs) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(net_revenue_inr) AS net_revenue_inr,
        SUM(rider_cost_inr) AS rider_cost_inr,
        SUM(packaging_cost_inr) AS packaging_cost_inr,
        SUM(allocated_store_cost_inr) AS allocated_store_cost_inr,
        SUM(contribution_margin_inr) AS cm_after_allocated_store_inr
    FROM mart.fact_order_economics
    GROUP BY 1, 2, 3, 4, 5
),
unalloc_wk_city AS (
    SELECT
        week_num,
        city,
        TRUE AS is_night,
        SUM(unallocated_store_cost_inr) AS unallocated_store_cost_inr,
        SUM(fixed_store_cost_inr) AS total_fixed_store_cost_inr,
        COUNT(*) AS eligible_store_nights,
        SUM(CASE WHEN NOT has_orders THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM mart.fact_store_night_costs
    GROUP BY week_num, city
)
SELECT
    o.week_num,
    o.since_launch,
    o.week_start_date,
    o.week_end_date,
    o.city,
    o.is_night,
    o.day_night_band,
    o.delivered_orders,
    o.unique_customers,
    ROUND(o.on_time_orders * 100.0 / NULLIF(o.delivered_orders, 0), 2) AS on_time_pct,
    ROUND(o.gmv, 2) AS gmv,
    ROUND(o.refund_gmv, 2) AS refund_gmv,
    ROUND(o.net_gmv, 2) AS net_gmv,
    ROUND(o.gmv / NULLIF(o.delivered_orders, 0), 2) AS aov_inr,
    ROUND(o.net_revenue_inr, 2) AS net_revenue_inr,
    ROUND(o.rider_cost_inr, 2) AS rider_cost_inr,
    ROUND(o.packaging_cost_inr, 2) AS packaging_cost_inr,
    ROUND(o.allocated_store_cost_inr + COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS total_store_cost_inr,
    ROUND(COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS unallocated_store_cost_inr,
    COALESCE(u.eligible_store_nights, 0) AS eligible_store_nights,
    COALESCE(u.zero_order_store_nights, 0) AS zero_order_store_nights,
    ROUND(o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0), 2) AS total_cm_inr,
    ROUND((o.cm_after_allocated_store_inr - COALESCE(u.unallocated_store_cost_inr, 0.0)) / NULLIF(o.delivered_orders, 0), 2) AS cm_per_order_inr
FROM order_agg o
LEFT JOIN unalloc_wk_city u
    ON o.week_num = u.week_num
    AND o.city = u.city
    AND o.is_night = u.is_night
ORDER BY o.week_num, o.is_night, o.city;
