# Milestone 3 — Analytical Data Modelling & Unit Economics Report

**Run ID:** `20261223T081346Z`  
**Database:** `data/zippto.duckdb` (`152.51 MiB`, DuckDB `1.5.1`, **not compacted/overwritten**, excluded via `.gitignore`)  
**Overall Status:** **`PASS`** (`29/29` independent validation checks passed)  
**Prior Layers (`raw`, `meta`, `stg`, `audit`) Unchanged:** `True` | **Source SHA-256 Intact:** `True`

---

## 1. Mart Tables Created (`mart` schema)

| table_name | rows | cols |
| --- | --- | --- |
| mart.business_question_answers | 11 | 6 |
| mart.dim_customers | 42000 | 6 |
| mart.dim_date | 112 | 12 |
| mart.dim_hour_band | 24 | 6 |
| mart.dim_riders | 240 | 2 |
| mart.dim_stores | 28 | 3 |
| mart.fact_order_economics | 316981 | 41 |
| mart.fact_orders | 316981 | 28 |
| mart.fact_refunds | 10005 | 28 |
| mart.fact_store_night_costs | 896 | 11 |
| mart.mart_city_hour_band_economics | 12 | 31 |
| mart.mart_customer_night_metrics | 42000 | 31 |
| mart.mart_unit_economics_by_hour_band | 9 | 13 |
| mart.mart_weekly_city_performance | 96 | 23 |

---

## 2. Store-Night Fixed-Cost Calendar & Reconciliation (`2026-09-28` to `2026-11-22`, 16 stores × 56 nights = 896 store-nights)

| city | eligible_store_nights | zero_order_nights | min_ord | med_ord | max_ord | total_night_orders | fixed_cost_inr | allocated_cost_inr | unallocated_cost_inr | avg_store_cost_per_order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 224 | 0.0 | 24 | 45.0 | 66 | 10070.0 | 515200.0 | 515200.0 | 0.0 | 51.16 |
| Gurugram | 224 | 0.0 | 10 | 23.0 | 35 | 5239.0 | 515200.0 | 515200.0 | 0.0 | 98.34 |
| Hyderabad | 224 | 0.0 | 12 | 22.5 | 34 | 5061.0 | 515200.0 | 515200.0 | 0.0 | 101.8 |
| Mumbai | 224 | 0.0 | 21 | 40.0 | 61 | 8973.0 | 515200.0 | 515200.0 | 0.0 | 57.42 |

---

## 3. Unit Economics Since Launch — City × Day/Night

| city | day_night_band | delivered_orders | on_time_pct | gmv | refund_gmv | net_gmv | refund_rate_pct | aov_inr | net_revenue_inr | rider_cost_inr | packaging_cost_inr | total_store_cost_inr | unallocated_store_cost_inr | cm_pre_store_inr | cm_per_order_inr | total_cm_inr | cm_per_order_ex_refund_inr | cm_per_order_prorated_disc_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | Night | 10070 | 80.26 | 4806626.25 | 133805.16 | 4672821.09 | 2.78 | 477.32 | 1122497.14 | 584060.0 | 70490.0 | 515200.0 | 0.0 | 467947.14 | -4.69 | -47252.86 | -1.77 | -4.63 |
| Gurugram | Night | 5239 | 79.92 | 2469618.56 | 67463.41 | 2402155.15 | 2.73 | 471.39 | 575513.1 | 303862.0 | 36673.0 | 515200.0 | 0.0 | 234978.1 | -53.49 | -280221.9 | -50.65 | -53.43 |
| Hyderabad | Night | 5061 | 80.08 | 2420228.8 | 58201.1 | 2362027.7 | 2.4 | 478.21 | 567464.58 | 293538.0 | 35427.0 | 515200.0 | 0.0 | 238499.58 | -54.67 | -276700.42 | -52.14 | -54.62 |
| Mumbai | Night | 8973 | 80.73 | 4243680.65 | 119528.61 | 4124152.04 | 2.82 | 472.94 | 987727.13 | 520434.0 | 62811.0 | 515200.0 | 0.0 | 404482.13 | -12.34 | -110717.87 | -9.41 | -12.27 |
| Bengaluru | Day | 48679 | 66.46 | 27962302.45 | 511351.8 | 27450950.65 | 1.83 | 574.42 | 6644092.97 | 1694742.0 | 340753.0 | 0.0 | 0.0 | 4608597.97 | 94.67 | 4608597.97 | 96.98 | 94.72 |
| Gurugram | Day | 25770 | 66.2 | 14882048.36 | 266830.85 | 14615217.51 | 1.79 | 577.5 | 3534557.34 | 897068.0 | 180390.0 | 0.0 | 0.0 | 2457099.34 | 95.35 | 2457099.34 | 97.63 | 95.39 |
| Hyderabad | Day | 25581 | 66.81 | 14712791.02 | 258966.2 | 14453824.82 | 1.76 | 575.15 | 3497145.44 | 890202.0 | 179067.0 | 0.0 | 0.0 | 2427876.44 | 94.91 | 2427876.44 | 97.14 | 94.96 |
| Mumbai | Day | 44353 | 66.81 | 25506509.35 | 466633.9 | 25039875.45 | 1.83 | 575.08 | 6060636.81 | 1544258.0 | 310471.0 | 0.0 | 0.0 | 4205907.81 | 94.83 | 4205907.81 | 97.14 | 94.88 |

---

## 4. Unit Economics Since Launch — By Hour Band

| hour_band | delivered_orders | on_time_pct | aov_inr | net_revenue_per_order_inr | rider_cost_per_order_inr | packaging_cost_per_order_inr | store_cost_per_order_inr | cm_pre_store_per_order_inr | cm_per_order_inr | total_cm_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 00-03 Night | 29343 | 80.31 | 475.08 | 110.87 | 58.0 | 7.0 | 70.23 | 45.87 | -24.36 | -714893.05 |
| 06-11 Morning | 30545 | 66.46 | 573.51 | 136.25 | 34.0 | 7.0 | 0.0 | 95.25 | 95.25 | 2909276.88 |
| 12-16 Afternoon | 39435 | 67.13 | 579.37 | 137.58 | 34.0 | 7.0 | 0.0 | 96.58 | 96.58 | 3808675.75 |
| 17-21 Evening | 59747 | 66.1 | 573.48 | 136.34 | 34.0 | 7.0 | 0.0 | 95.34 | 95.34 | 5696426.92 |
| 22-23 Late Evening | 14656 | 67.34 | 575.48 | 136.68 | 42.0 | 7.0 | 0.0 | 87.68 | 87.68 | 1285102.0 |

### Refund Discount-Interaction Sensitivity (Since Launch)

| day_night_band | delivered_orders | base_refund_reversal_inr | prorated_disc_addback_inr | diff_per_order_inr |
| --- | --- | --- | --- | --- |
| Night | 29343 | 83379.62 | 1797.03 | 0.06 |
| Day | 144383 | 330832.21 | 7093.19 | 0.05 |

*(Base case uses `0.22 * (GMV - discount - refund_gmv_abs) + delivery_fee` — no double-counting of discount. Full refunds carry `refund_gmv_signed = -gmv` and `refund_discount = 0`. Adding back prorated discount on refunded merchandise changes CM by `< ₹0.25/order`.)*

---

## 5. Business Questions Answer Table (Q1–Q11)

| question_no | question | result_value | result_detail | definition_notes |
| --- | --- | --- | --- | --- |
| 1 | How many delivered orders are there after cleaning (all 16 weeks)? | 316981 | 316,981 unique non-test DELIVERED orders (2026-08-03 to 2026-11-22 IST) | Excludes duplicate copies (3,702), test orders (900), cancelled orders (8,661), and -R refund events (10,005). |
| 2 | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | 1. Bengaluru: INR 32123771.74 | 2. Mumbai: INR 29164027.49 | 3. Gurugram: INR 17017372.66 | 4. Hyderabad: INR 16815852.52 | Total post-launch net GMV = INR 95121024.41 | Delivered orders with created_at_ist >= 2026-09-28 00:00 IST. Refunds attributed to original order timestamp and city (Decision #1). |
| 3 | What share of orders since launch are night orders (%)? | 16.89% | 29343 night / 173726 total post-launch delivered orders | Denominator = all cleaned delivered orders placed on or after 2026-09-28 00:00 IST. Night = 00:00-03:59 IST. |
| 4 | What is the average order value (GMV) of night orders and of day orders since launch? | Night: INR 475.08 | Day: INR 575.3 | Calculated as SUM(gross GMV) / COUNT(delivered orders) per band since 2026-09-28 | Uses pre-discount, pre-refund delivered GMV per questions.md ("average order value (GMV)"). |
| 5 | What is the on-time % (delivered within the promised minutes) for night and for day orders since launch? | Night: 80.31% | Day: 66.58% | Night: 23566/29343 | Day: 96136/144383 | is_on_time = (delivered_minutes <= promised_minutes). Night promises 15 min; Day promises 10 min. |
| 6 | What is the contribution margin per order for night and for day orders since launch? | Night: INR -24.36 | Day: INR 94.88 | Night total CM: INR -714893.05 | Day total CM: INR 13699481.56 | Net revenue = 0.22*(GMV - discount - refund_gmv_abs) + delivery_fee. Minus rider cost (₹58 night / ₹34-42 day), packaging (₹7), and complete night store-night cost (₹2,300 * 16 stores * 56 nights = ₹2,060,800, incl. any zero-order store-nights). |
| 7 | Which city has the most negative contribution margin per night order? | Hyderabad (INR -54.67/order) | Hyderabad: INR -54.67 | Gurugram: INR -53.49 | Mumbai: INR -12.34 | Bengaluru: INR -4.69 | Includes allocated + unallocated night store-night costs per city divided by delivered night orders since 2026-09-28. |
| 8 | What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more? | 85.72% | 7687 repeat / 8968 night customers | Denominator = unique customers with >=1 cleaned delivered night order since 2026-09-28. Numerator = those with >=2. |
| 9 | What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch? | Night: 2.72% | Day: 1.81% | Night: INR 378998.28 / 13940154.26 | Day: INR 1503782.75 / 83063651.18 | Refunds attributed to original order timestamp/band (Decision #1). Ratio = SUM(refund_gmv_abs) / SUM(gross delivered GMV). |
| 10 | How many duplicate order rows did you remove? | 3702 | 3,562 base order dup copies + 123 refund dup copies + 17 test order dup copies = 3,702 total extra rows removed | All 3,702 duplicate groups had 0 business-critical conflicts after UTC->IST timestamp and city standardisation. |
| 11 | How many raw rows have timestamps stamped in UTC? | 102224 | All 102,224 raw legacy_pos rows end in Z (30.04% of 340,249 raw rows) | After deduplication, 100,367 unique order events carry is_raw_utc = TRUE (converted UTC -> Asia/Kolkata). |

### Q12 Source Readiness Preview (`mart.mart_customer_night_metrics`, n = 42,000 assigned users)

| experiment_group | assigned_users | night_buyers | total_night_orders | night_orders_per_user |
| --- | --- | --- | --- | --- |
| control | 20902 | 4426.0 | 13589.0 | 0.6501 |
| free_delivery | 21098 | 4542.0 | 15754.0 | 0.7467 |

*(Full statistical hypothesis testing, CIs, SRM, balance, and novelty analysis are deferred to Milestone 4.)*

---

## 6. Manual Single-Order Spot-Check (5 Representative Orders)

| sample_type | order_id | city | order_date | order_hour_ist | gmv | discount | refund_gmv_abs | delivery_fee | net_rev_sql | rider_cost_inr | packaging_cost_inr | store_cost_sql | cm_sql | cm_manual |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Night refunded | O0165463 | Hyderabad | 2026-09-30 00:00:00 | 1 | 273.44 | 41.02 | 87.5 | 0.0 | 31.88 | 58.0 | 7.0 | 79.31 | -112.43 | -112.43 |
| Day (discounted + refunded) | O0147003 | Hyderabad | 2026-10-03 00:00:00 | 14 | 637.72 | 75.0 | 133.92 | 15.0 | 109.34 | 34.0 | 7.0 | 0.0 | 68.34 | 68.34 |
| Night free_delivery (fee=0) | O0165436 | Bengaluru | 2026-09-30 00:00:00 | 0 | 291.07 | 0.0 | 0.0 | 0.0 | 64.04 | 58.0 | 7.0 | 41.82 | -42.78 | -42.78 |
| Day (non-refunded, no promo) | O0146979 | Mumbai | 2026-09-29 00:00:00 | 12 | 452.68 | 0.0 | 0.0 | 15.0 | 114.59 | 34.0 | 7.0 | 0.0 | 73.59 | 73.59 |
| Night control (fee=25) | O0165438 | Hyderabad | 2026-09-30 00:00:00 | 3 | 184.3 | 0.0 | 0.0 | 25.0 | 65.55 | 58.0 | 7.0 | 71.88 | -71.33 | -71.33 |

---

## 7. Independent SQL vs Python/Pandas Validation (29/29 PASS)

| check | sql_value | python_value | abs_diff | status |
| --- | --- | --- | --- | --- |
| all_delivered_orders | 316981.0 | 316981.0 | 0.0 | PASS |
| post_launch_delivered_orders | 173726.0 | 173726.0 | 0.0 | PASS |
| post_launch_night_orders | 29343.0 | 29343.0 | 0.0 | PASS |
| post_launch_day_orders | 144383.0 | 144383.0 | 0.0 | PASS |
| post_launch_gross_gmv | 97003805.44 | 97003805.44 | 0.0 | PASS |
| post_launch_refund_gmv | 1882781.03 | 1882781.03 | 0.0 | PASS |
| post_launch_net_gmv | 95121024.41 | 95121024.41 | 0.0 | PASS |
| post_launch_net_revenue_inr | 22989634.503 | 22989634.503 | 0.0 | PASS |
| post_launch_night_total_cm_inr | -714893.0512 | -714893.0512 | 0.0 | PASS |
| post_launch_night_cm_per_order | -24.3633 | -24.3633 | 0.0 | PASS |
| post_launch_day_total_cm_inr | 13699481.5542 | 13699481.5542 | 0.0 | PASS |
| post_launch_day_cm_per_order | 94.8829 | 94.8829 | 0.0 | PASS |
| post_launch_rider_cost_inr | 6728164.0 | 6728164.0 | 0.0 | PASS |
| post_launch_packaging_cost_inr | 1216082.0 | 1216082.0 | 0.0 | PASS |
| post_launch_allocated_store_cost_inr | 2060800.0 | 2060800.0 | 0.0 | PASS |
| eligible_store_nights_count | 896.0 | 896.0 | 0.0 | PASS |
| store_cost_fixed_reconciliation | 2060800.0 | 2060800.0 | 0.0 | PASS |
| store_cost_vs_python_total | 2060800.0 | 2060800.0 | 0.0 | PASS |
| store_cost_allocated_plus_unalloc_eq_order_sum | 2060800.0 | 2060800.0 | 0.0 | PASS |
| post_launch_night_on_time_orders | 23566.0 | 23566.0 | 0.0 | PASS |
| post_launch_day_on_time_orders | 96136.0 | 96136.0 | 0.0 | PASS |
| city_mart_vs_orders_total_cm | 12984588.51 | 12984588.503 | 0.007 | PASS |
| hour_band_mart_vs_orders_total_cm | 12984588.5 | 12984588.503 | 0.003 | PASS |
| weekly_mart_vs_orders_total_cm | 12984588.53 | 12984588.503 | 0.027 | PASS |
| city_mart_vs_orders_count | 173726.0 | 173726.0 | 0.0 | PASS |
| hour_band_mart_vs_orders_count | 173726.0 | 173726.0 | 0.0 | PASS |
| weekly_mart_vs_orders_count | 173726.0 | 173726.0 | 0.0 | PASS |
| zero_join_multiplication_order_econ | 0.0 | 0.0 | 0.0 | PASS |
| refund_original_vs_event_separation_preserved | 1357.0 | 2946.0 | 1589.0 | PASS |
