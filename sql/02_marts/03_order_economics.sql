-- =============================================================================
-- 03_order_economics.sql
-- Purpose : Build order-level unit economics table in `mart` schema.
--    Grain  : 1 row per unique non-test DELIVERED order (PK: order_id)
--    Lineage: mart.fact_orders
--             LEFT JOIN pre-aggregated mart.fact_refunds (1:0..1, verified unique)
--             LEFT JOIN mart.dim_hour_band (rider cost by IST hour)
--             CROSS JOIN stg.cost_sheet (22% margin, ₹7 packaging)
--             LEFT JOIN mart.fact_store_night_costs (allocated night store cost)
--
-- Refund & Discount Treatment (Decision #3):
--    - Cost sheet formula: Net revenue = 22% of (GMV - discount) + delivery fee.
--    - Inspection confirmed refund_gmv_abs is stored on pre-discount GMV
--      (e.g., full refunds have refund_gmv_signed = -gmv, refund_discount = 0).
--    - Subtracting 22% * refund_gmv_abs reverses the 22% gross margin on refunded
--      merchandise WITHOUT subtracting `discount` a second time:
--          net_revenue_inr = 0.22 * (gmv - discount - refund_gmv_abs) + delivery_fee
--    - Sensitivity columns (`*_prorated_disc_inr` and `*_ex_refund_inr`) are
--      retained side-by-side for audit transparency.
-- =============================================================================

CREATE OR REPLACE TABLE mart.fact_order_economics AS
WITH refunds_by_order AS (
    SELECT
        original_order_id AS order_id,
        COUNT(*) AS refund_event_count,
        SUM(refund_gmv_abs) AS refund_gmv_abs,
        SUM(refund_gmv_signed) AS refund_gmv_signed,
        MIN(refund_created_at_ist) AS refund_created_at_ist
    FROM mart.fact_refunds
    WHERE is_matched_to_delivered_order = TRUE
    GROUP BY original_order_id
)
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.order_date,
    o.order_hour_ist,
    o.created_at_ist,
    o.week_num,
    o.since_launch,
    o.hour_band,
    o.hour_band_sort,
    o.is_night,
    o.day_night_band,
    o.experiment_group,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    o.is_on_time,

    -- Merchandise & refund values (DECIMAL precision for money, DOUBLE for ratios)
    o.gmv,
    o.discount,
    o.delivery_fee,
    COALESCE(r.refund_event_count, 0) AS refund_event_count,
    (COALESCE(r.refund_event_count, 0) > 0) AS has_refund,
    COALESCE(r.refund_gmv_abs, CAST(0 AS DECIMAL(12, 2))) AS refund_gmv_abs,
    (o.gmv - COALESCE(r.refund_gmv_abs, CAST(0 AS DECIMAL(12, 2)))) AS net_gmv,
    r.refund_created_at_ist,

    -- Revenue build-up (exact base-case formula per Decision #3 & cost_sheet.json)
    CAST(cs.gross_margin_on_goods AS DOUBLE) AS gross_margin_rate,
    CAST(cs.gross_margin_on_goods AS DOUBLE) * CAST((o.gmv - o.discount) AS DOUBLE)
        AS gross_margin_before_refund_inr,
    CAST(cs.gross_margin_on_goods AS DOUBLE) * CAST(COALESCE(r.refund_gmv_abs, 0) AS DOUBLE)
        AS refund_margin_reversal_inr,
    CAST(cs.gross_margin_on_goods AS DOUBLE)
        * CAST((o.gmv - o.discount - COALESCE(r.refund_gmv_abs, 0)) AS DOUBLE)
        AS net_goods_margin_inr,
    CAST(cs.gross_margin_on_goods AS DOUBLE)
        * CAST((o.gmv - o.discount - COALESCE(r.refund_gmv_abs, 0)) AS DOUBLE)
        + CAST(o.delivery_fee AS DOUBLE)
        AS net_revenue_inr,

    -- Cost build-up
    CAST(hb.rider_cost_per_order_inr AS DOUBLE) AS rider_cost_inr,
    CAST(cs.packaging_cost_per_order AS DOUBLE) AS packaging_cost_inr,
    CASE
        WHEN o.is_night AND o.since_launch
            THEN CAST(COALESCE(sn.store_cost_per_order_inr, 0) AS DOUBLE)
        ELSE 0.0
    END AS allocated_store_cost_inr,
    CAST(hb.rider_cost_per_order_inr AS DOUBLE)
        + CAST(cs.packaging_cost_per_order AS DOUBLE)
        + CASE
              WHEN o.is_night AND o.since_launch
                  THEN CAST(COALESCE(sn.store_cost_per_order_inr, 0) AS DOUBLE)
              ELSE 0.0
          END
        AS total_cost_inr,

    -- Contribution margin (base case)
    (
        CAST(cs.gross_margin_on_goods AS DOUBLE)
            * CAST((o.gmv - o.discount - COALESCE(r.refund_gmv_abs, 0)) AS DOUBLE)
        + CAST(o.delivery_fee AS DOUBLE)
    )
    - CAST(hb.rider_cost_per_order_inr AS DOUBLE)
    - CAST(cs.packaging_cost_per_order AS DOUBLE)
        AS contribution_margin_pre_store_inr,

    (
        CAST(cs.gross_margin_on_goods AS DOUBLE)
            * CAST((o.gmv - o.discount - COALESCE(r.refund_gmv_abs, 0)) AS DOUBLE)
        + CAST(o.delivery_fee AS DOUBLE)
    )
    - CAST(hb.rider_cost_per_order_inr AS DOUBLE)
    - CAST(cs.packaging_cost_per_order AS DOUBLE)
    - CASE
          WHEN o.is_night AND o.since_launch
              THEN CAST(COALESCE(sn.store_cost_per_order_inr, 0) AS DOUBLE)
          ELSE 0.0
      END
        AS contribution_margin_inr,

    -- Sensitivity columns (transparently audited, NOT used as base case)
    -- (a) Ex-refund CM (ignores refund margin reversal)
    (
        CAST(cs.gross_margin_on_goods AS DOUBLE) * CAST((o.gmv - o.discount) AS DOUBLE)
        + CAST(o.delivery_fee AS DOUBLE)
        - CAST(hb.rider_cost_per_order_inr AS DOUBLE)
        - CAST(cs.packaging_cost_per_order AS DOUBLE)
        - CASE
              WHEN o.is_night AND o.since_launch
                  THEN CAST(COALESCE(sn.store_cost_per_order_inr, 0) AS DOUBLE)
              ELSE 0.0
          END
    ) AS contribution_margin_ex_refund_inr,

    -- (b) Prorated discount reversal on refunded merchandise
    --     (adds back 22% * refund_gmv * discount/gmv on refunded discounted orders)
    CAST(cs.gross_margin_on_goods AS DOUBLE)
        * CASE
              WHEN o.gmv > 0 AND COALESCE(r.refund_gmv_abs, 0) > 0
                  THEN CAST(r.refund_gmv_abs AS DOUBLE) * (CAST(o.discount AS DOUBLE) / CAST(o.gmv AS DOUBLE))
              ELSE 0.0
          END
        AS prorated_refund_discount_addback_inr,
    (
        CAST(cs.gross_margin_on_goods AS DOUBLE)
            * CAST((o.gmv - o.discount - COALESCE(r.refund_gmv_abs, 0)) AS DOUBLE)
        + CAST(cs.gross_margin_on_goods AS DOUBLE)
            * CASE
                  WHEN o.gmv > 0 AND COALESCE(r.refund_gmv_abs, 0) > 0
                      THEN CAST(r.refund_gmv_abs AS DOUBLE) * (CAST(o.discount AS DOUBLE) / CAST(o.gmv AS DOUBLE))
                  ELSE 0.0
              END
        + CAST(o.delivery_fee AS DOUBLE)
        - CAST(hb.rider_cost_per_order_inr AS DOUBLE)
        - CAST(cs.packaging_cost_per_order AS DOUBLE)
        - CASE
              WHEN o.is_night AND o.since_launch
                  THEN CAST(COALESCE(sn.store_cost_per_order_inr, 0) AS DOUBLE)
              ELSE 0.0
          END
    ) AS contribution_margin_prorated_disc_inr

FROM mart.fact_orders o
LEFT JOIN refunds_by_order r
    ON o.order_id = r.order_id
LEFT JOIN mart.dim_hour_band hb
    ON o.order_hour_ist = hb.hour_ist
CROSS JOIN stg.cost_sheet cs
LEFT JOIN mart.fact_store_night_costs sn
    ON o.is_night = TRUE
    AND o.since_launch = TRUE
    AND o.store_id = sn.store_id
    AND o.order_date = sn.night_date;
