# Milestone 2 — Staging & Data Cleaning Report

**Run ID:** `20261222T140111Z`  
**Database:** `data/zippto.duckdb` (`132.51 MiB`, DuckDB `1.5.1`)  
**Overall Status:** **`PASS`** (`36/36` validation checks passed)  
**Raw Layer Unchanged:** `True` | **Source SHA-256 Unchanged:** `True`

---

## 1. Cleaning Rules & Decisions

1. **Timestamp Standardisation (`02_stg_orders_standardized.sql`)**
   - Preserves original `created_at_raw` string verbatim.
   - Explicit UTC (`Z`) and explicit offset (`±HH:MM` / `±HHMM`) strings are parsed as `TIMESTAMPTZ` and converted to `Asia/Kolkata` wall-clock `TIMESTAMP` (`created_at_ist`), independent of DuckDB session timezone.
   - Naive `YYYY-MM-DD HH:MM:SS` / `YYYY-MM-DDTHH:MM:SS` timestamps from `app` are interpreted directly as `Asia/Kolkata` IST (`source_timezone = 'IST_ASSUMED'`).
   - Exact instant also saved as `created_at_utc` (`TIMESTAMPTZ`). Unparseable/null values set `is_timestamp_valid = FALSE` and route to `audit.quarantined_orders`.
2. **City Standardisation (`01_stg_dimensions.sql`, `02_stg_orders_standardized.sql`)**
   - Retains `city_raw` verbatim.
   - Maps `LOWER(TRIM(city_raw))` strictly to: `Bengaluru` (`bengaluru`, `bangalore`, `blr`), `Mumbai` (`mumbai`, `bombay`), `Gurugram` (`gurugram`, `gurgaon`), `Hyderabad` (`hyderabad`, `hyd`).
   - Unknown cities map to `NULL` with `is_city_mapped = FALSE` and route to `audit.quarantined_orders` (never silently assigned).
3. **Deterministic Duplicate Resolution (`03_dup_resolution.sql`)**
   - Compares all rows sharing `order_id` **after** timestamp and city standardisation across all business-critical fields (`customer_id`, `store_id`, `rider_id`, `city`, `created_at_ist`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, `is_test`).
   - Equivalent groups are collapsed with deterministic priority: `app` over `legacy_pos`, then canonical `city_raw`, then lowest `raw_row_num`. Provenance (`duplicate_raw_count`, `all_source_systems`, `had_utc_copy`, `had_noncanonical_city_copy`) is preserved.
   - Any group with a conflicting business-critical field after standardisation is routed to `audit.quarantined_orders`.
4. **Order-Event Classification (`04_stg_order_events.sql`)**
   - Verifies `-R` suffix strictly together with `status = 'REFUNDED'`.
   - Separates `DELIVERED_ORDER`, `CANCELLED_ORDER`, `REFUND_EVENT`, and `TEST_ORDER` into dedicated staging tables while keeping `stg.order_events` unified.
   - Links every `REFUND_EVENT` back to its `original_order_id`, recording `original_order_created_at_ist`, `refund_lag_hours`, and `refund_ratio`.
5. **Typed Columns & Supporting Tables (`01_stg_dimensions.sql`, `02_stg_orders_standardized.sql`)**
   - Currency fields (`gmv`, `discount`, `delivery_fee`, `rider_cost_per_order`) cast safely via `TRY_CAST` to `DECIMAL(12,2)` / `DECIMAL(10,2)`.
   - Dates cast to `DATE`; flags cast to `BOOLEAN`; `delivered_minutes` cast to `DOUBLE`; `promised_minutes` and `hour` cast to `INTEGER`.
   - All raw string representations preserved alongside typed columns.

---

## 2. Tables Created (`stg` and `audit` schemas)

| table_name | rows | cols |
| --- | --- | --- |
| audit.city_report | 13 | 6 |
| audit.cross_table_city_check | 4 | 3 |
| audit.dq_validation_results | 36 | 5 |
| audit.duplicate_order_resolution | 3702 | 15 |
| audit.quarantined_orders | 0 | 37 |
| audit.reconciliation_summary | 17 | 5 |
| audit.timestamp_report | 4 | 10 |
| stg.cancelled_orders | 8661 | 25 |
| stg.cost_rider_by_hour | 24 | 4 |
| stg.cost_sheet | 1 | 4 |
| stg.customers | 42000 | 7 |
| stg.delivered_orders | 316981 | 25 |
| stg.experiment_assignment | 42000 | 7 |
| stg.order_events | 336547 | 33 |
| stg.orders_deduplicated | 336547 | 28 |
| stg.orders_standardized | 340249 | 36 |
| stg.refund_events | 10005 | 28 |
| stg.riders | 240 | 4 |
| stg.stores | 28 | 6 |
| stg.test_orders | 900 | 24 |

---

## 3. Timestamp Standardisation Report

| stage | timestamp_format | source_timezone | source_system | row_count | invalid_count | min_ist | max_ist |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deduplicated_order_events | ISO_UTC_Z | UTC | legacy_pos | 100367 | 0.0 | 2026-08-03 06:00:34 | 2026-11-23 05:03:47 |
| deduplicated_order_events | NAIVE_SPACE_IST | IST_ASSUMED | app | 236180 | 0.0 | 2026-08-03 06:00:31 | 2026-11-23 04:33:26 |
| raw_orders | ISO_UTC_Z | UTC | legacy_pos | 102224 | 0.0 | 2026-08-03 06:00:34 | 2026-11-23 05:03:47 |
| raw_orders | NAIVE_SPACE_IST | IST_ASSUMED | app | 238025 | 0.0 | 2026-08-03 06:00:31 | 2026-11-23 04:33:26 |

---

## 4. City Standardisation & Cross-Table Consistency

| city_raw | canonical_city | city_issue_type | is_city_mapped | raw_row_count | pct_of_raw_orders |
| --- | --- | --- | --- | --- | --- |
| Bengaluru | Bengaluru | CANONICAL | True | 80300 | 23.6 |
| Mumbai | Mumbai | CANONICAL | True | 72839 | 21.408 |
| Gurugram | Gurugram | CANONICAL | True | 42640 | 12.532 |
| Hyderabad | Hyderabad | CANONICAL | True | 42111 | 12.377 |
| Bombay | Mumbai | ALIAS_ABBREVIATION | True | 15687 | 4.61 |
| mumbai | Mumbai | CASE_ONLY | True | 15577 | 4.578 |
| bengaluru  | Bengaluru | CASE_AND_WHITESPACE | True | 11624 | 3.416 |
| Bangalore | Bengaluru | ALIAS_ABBREVIATION | True | 11578 | 3.403 |
| BLR | Bengaluru | ALIAS_ABBREVIATION | True | 11501 | 3.38 |
| Gurgaon | Gurugram | ALIAS_ABBREVIATION | True | 9228 | 2.712 |
| gurugram | Gurugram | CASE_ONLY | True | 9088 | 2.671 |
| hyderabad  | Hyderabad | CASE_AND_WHITESPACE | True | 9041 | 2.657 |
| Hyd | Hyderabad | ALIAS_ABBREVIATION | True | 9035 | 2.655 |

### Cross-Table Consistency

| comparison | checked_rows | mismatch_rows |
| --- | --- | --- |
| orders vs stores (all non-test events) | 335647 | 0.0 |
| orders vs riders (all non-test events) | 335647 | 0.0 |
| orders vs customers (all non-test events) | 335647 | 0.0 |
| orders vs stores (test orders) | 900 | 0.0 |

---

## 5. Duplicate-Resolution Report

### Totals by Decision

| resolution_decision | dup_groups | raw_rows_involved | extra_copies |
| --- | --- | --- | --- |
| DEDUPLICATED_EQUIVALENT | 3702 | 7404.0 | 3702.0 |

### By Raw Differing Fields

| raw_differing_fields | resolution_decision | dup_groups | extra_copies |
| --- | --- | --- | --- |
| NONE (exact raw duplicate) | DEDUPLICATED_EQUIVALENT | 1133 | 1133.0 |
| city | DEDUPLICATED_EQUIVALENT | 1022 | 1022.0 |
| created_at, source_system | DEDUPLICATED_EQUIVALENT | 775 | 775.0 |
| city, created_at, source_system | DEDUPLICATED_EQUIVALENT | 772 | 772.0 |

### By Source-System Combination

| all_source_systems | representative_source_system | dup_groups |
| --- | --- | --- |
| app | app | 1845 |
| app | legacy_pos | app | 1547 |
| legacy_pos | legacy_pos | 310 |

---

## 6. Refund Linkage Summary

- Unique refund events: **10005** (matched: **10005.0**, unmatched: **0.0**)
- Refund lag (refund − original order): min **6.0 h**, median **6.0 h**, max **6.0 h**
- Full refunds (`ratio = 1.0`): **66.0** | Partial refunds (`ratio < 1.0`): **9939.0**
- Refunds spilling into `00:00–03:59 IST` from non-night base orders: **2946.0**

---

## 7. Before-and-After Reconciliation

| metric | category | row_count | notes |
| --- | --- | --- | --- |
| raw_orders | Non-exclusive raw total | 340249.0 | Total rows landed in raw.orders (unchanged from source) |
| raw_utc_timestamp_rows | Overlapping raw flag | 102224.0 | Raw rows ending in Z (legacy_pos), converted UTC -> Asia/Kolkata |
| raw_noncanonical_city_rows | Overlapping raw flag | 102359.0 | Raw rows with alias, case, or trailing whitespace city value |
| raw_test_rows | Overlapping raw flag | 917.0 | Raw rows flagged is_test=True (includes duplicate test copies) |
| raw_refund_rows | Overlapping raw flag | 10128.0 | Raw refund rows (includes duplicate refund copies) |
| raw_cancelled_rows | Overlapping raw flag | 8793.0 | Raw cancelled rows (includes test & duplicate cancelled copies) |
| raw_delivered_rows | Overlapping raw flag | 321328.0 | Raw delivered rows (includes test & duplicate delivered copies) |
| duplicate_groups_resolved | Deduplication audit | 3702.0 | Duplicate order_id groups proven equivalent after standardisation |
| duplicate_copies_removed | Disjoint deduction | 3702.0 | Extra duplicate copies collapsed (raw total - unique events - quarantined) |
| quarantined_rows | Disjoint deduction | 0.0 | Rows held in audit.quarantined_orders for manual review |
| unique_order_events | Disjoint staging total | 336547.0 | stg.order_events = delivered + cancelled + refund + test + unknown |
| stg_delivered_orders | Disjoint event class | 316981.0 | Unique non-test DELIVERED orders |
| stg_cancelled_orders | Disjoint event class | 8661.0 | Unique non-test CANCELLED orders |
| stg_refund_events | Disjoint event class | 10005.0 | Unique REFUNDED (-R) events linked to original orders |
| stg_test_orders | Disjoint event class | 900.0 | Unique is_test=True orders retained for audit |
| stg_unknown_classification | Disjoint event class | 0.0 | Must be 0 |
| reconciliation_diff | Invariant check (must be 0) | 0.0 | raw_orders - duplicate_copies_removed - quarantined_rows - unique_order_events |

---

## 8. Automated Data-Quality Validation (36/36 PASS)

| check_name | domain | failing_rows | expected_max | status |
| --- | --- | --- | --- | --- |
| cross_table_city_mismatch_customer | consistency | 0.0 | 0 | PASS |
| cross_table_city_mismatch_rider | consistency | 0.0 | 0 | PASS |
| cross_table_city_mismatch_store | consistency | 0.0 | 0 | PASS |
| rider_cost_missing_hours_0_to_23 | costs | 0.0 | 0 | PASS |
| duplicate_customer_ids | customers | 0.0 | 0 | PASS |
| invalid_customer_signup_dates | customers | 0.0 | 0 | PASS |
| unmapped_cities_customers | customers | 0.0 | 0 | PASS |
| customers_missing_experiment_assignment | experiment | 0.0 | 0 | PASS |
| duplicate_experiment_customer_ids | experiment | 0.0 | 0 | PASS |
| experiment_customers_missing_from_customers | experiment | 0.0 | 0 | PASS |
| invalid_experiment_groups | experiment | 0.0 | 0 | PASS |
| orphan_customers_non_test | integrity | 0.0 | 0 | PASS |
| orphan_riders_all | integrity | 0.0 | 0 | PASS |
| orphan_stores_all | integrity | 0.0 | 0 | PASS |
| discount_exceeds_gmv_delivered | numerics | 0.0 | 0 | PASS |
| negative_discount_or_fee_non_test | numerics | 0.0 | 0 | PASS |
| non_negative_gmv_on_refunds | numerics | 0.0 | 0 | PASS |
| non_positive_gmv_on_delivered | numerics | 0.0 | 0 | PASS |
| numeric_or_bool_parse_errors | numerics | 0.0 | 0 | PASS |
| duplicate_order_ids_after_dedup | orders | 0.0 | 0 | PASS |
| invalid_or_missing_timestamps_raw_std | orders | 0.0 | 0 | PASS |
| missing_delivered_minutes_on_delivered | orders | 0.0 | 0 | PASS |
| non_positive_delivered_minutes | orders | 0.0 | 0 | PASS |
| unexpected_status_values | orders | 0.0 | 0 | PASS |
| unknown_event_classifications | orders | 0.0 | 0 | PASS |
| unmapped_cities_orders | orders | 0.0 | 0 | PASS |
| quarantined_rows_review_needed | quarantine | 0.0 | 0 | PASS |
| raw_vs_stg_exact_sum_check | reconciliation | 0.0 | 0 | PASS |
| reconciliation_balance_mismatch | reconciliation | 0.0 | 0 | PASS |
| dash_r_without_refund_status | refunds | 0.0 | 0 | PASS |
| refund_status_without_dash_r | refunds | 0.0 | 0 | PASS |
| unmatched_refund_events | refunds | 0.0 | 0 | PASS |
| duplicate_rider_ids | riders | 0.0 | 0 | PASS |
| unmapped_cities_riders | riders | 0.0 | 0 | PASS |
| duplicate_store_ids | stores | 0.0 | 0 | PASS |
| unmapped_cities_stores | stores | 0.0 | 0 | PASS |
