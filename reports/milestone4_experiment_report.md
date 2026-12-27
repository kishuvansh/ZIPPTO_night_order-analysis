# Milestone 4 — Free-Delivery A/B Experiment Statistical Report

**Run ID:** `20261223T123549Z` | **Seed:** `42` | **Bootstrap Draws:** `5,000`  
**Experiment Window:** `2026-09-28 00:00:00 IST` to `2026-11-22 23:59:59 IST` (8 complete Mon–Sun weeks, Weeks 9–16)  
**Overall Status:** **`PASS`** (`19/19` validation checks passed)  
**Assignment Unit:** `customer_id` (`n = 42,000`: `free_delivery = 21,098` [50.23%], `control = 20,902` [49.77%])

---

## 1. Randomisation & Baseline Balance Validation

> **Important distinction:** Baseline balance checks confirm whether the randomisation mechanism divided users fairly *before* launch. They do **not** measure treatment effectiveness.

- **Overall SRM (50/50 split):** `chi² = 0.9147`, `p = 0.3389` (exact binomial `p = 0.3413`) — **no SRM detected**.
- **Omnibus City Balance:** `chi² = 2.4062`, `p = 0.4925`.

### Per-City SRM Check

| city | control_n | treat_n | treat_pct | chi2 | p_value |
| --- | --- | --- | --- | --- | --- |
| Bengaluru | 7119 | 7255 | 50.473 | 1.2868 | 0.2566 |
| Gurugram | 3798 | 3729 | 49.542 | 0.6325 | 0.4264 |
| Hyderabad | 3731 | 3727 | 49.973 | 0.0021 | 0.9631 |
| Mumbai | 6254 | 6387 | 50.526 | 1.3993 | 0.2368 |

### Baseline Covariate Balance (Weeks 1–8 Pre-Launch + Static Covariates)

| covariate | control_mean | control_sd | treat_mean | treat_sd | abs_diff | smd | test | p_value | notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Customer tenure at launch (days) | 256.5688 | 115.8006 | 253.6172 | 115.2467 | -2.9516 | -0.02555 | Welch t-test | 0.0088 | KS p=0.0214 |
| Pre-launch conversion (Weeks 1-8) | 0.8577 | 0.3494 | 0.8682 | 0.3383 | 0.0105 | 0.03058 | Two-prop z-test | 0.0017 |  |
| Pre-launch orders / customer (Weeks 1-8) | 3.4141 | 3.0688 | 3.4076 | 3.0245 | -0.0065 | -0.00215 | Welch t-test | 0.8257 | KS p=0.1823 |
| Pre-launch GMV / customer (INR) | 1972.9106 | 1849.8175 | 1961.7794 | 1815.3763 | -11.1312 | -0.00607 | Welch t-test | 0.5337 | KS p=0.1650 |
| Pre-launch net GMV / customer (INR) | 1938.3735 | 1822.4452 | 1925.2889 | 1785.8606 | -13.0846 | -0.00725 | Welch t-test | 0.4574 | KS p=0.1626 |
| Pre-launch CM / customer (INR) | 325.9711 | 315.6515 | 323.3703 | 308.7822 | -2.6008 | -0.00833 | Welch t-test | 0.3934 | KS p=0.1223 |
| City share: Bengaluru | 0.3406 | 0.4739 | 0.3439 | 0.475 | 0.0033 | 0.00692 | Two-prop z-test | 0.4784 | Omnibus city chi2=2.4062, p=0.4925 |
| City share: Gurugram | 0.1817 | 0.3856 | 0.1767 | 0.3815 | -0.005 | -0.01293 | Two-prop z-test | 0.1852 | Omnibus city chi2=2.4062, p=0.4925 |
| City share: Hyderabad | 0.1785 | 0.3829 | 0.1767 | 0.3814 | -0.0018 | -0.00484 | Two-prop z-test | 0.6203 | Omnibus city chi2=2.4062, p=0.4925 |
| City share: Mumbai | 0.2992 | 0.4579 | 0.3027 | 0.4595 | 0.0035 | 0.00768 | Two-prop z-test | 0.4311 | Omnibus city chi2=2.4062, p=0.4925 |

---

## 2. Primary Endpoint (Q12) & Secondary Business Metrics

- **Primary endpoint (`Q12`):** `night_orders_per_customer` — unadjusted two-sided test across all `42,000` assigned users (including `33,032` with zero night orders).
- **Secondary family (12 metrics):** Both raw p-values and **Holm-Bonferroni adjusted p-values** reported.
- **Note on AOV & per-order CM:** Conditional on placed orders; resampled **by customer** (cluster bootstrap) to preserve within-customer correlation across repeat orders, and subject to buyer-composition shifts.

| family | label | control_value | treat_value | abs_diff | rel_lift_pct | ci_95_low | ci_95_high | p_value_raw | p_value_holm | secondary_check |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PRIMARY (Q12) | Night orders per assigned customer | 0.6501 | 0.7467 | 0.0966 | +14.85% | 0.0667 | 0.1262 | 1.764e-10 | Primary | Welch t=6.391 (p=1.661e-10); MWU p=1.605e-02 |
| Conversion | Night conversion rate (≥1 night order) | 0.2118 | 0.2153 | 0.0035 | +1.67% | -0.0043 | 0.0114 | 0.3773 | 1.0000 |  |
| Conversion | Overall conversion rate (≥1 order any hour) | 0.8946 | 0.8950 | 0.0004 | +0.05% | -0.0055 | 0.0063 | 0.8909 | 1.0000 |  |
| Order Frequency | Day orders per assigned customer | 3.4213 | 3.4539 | 0.0326 | +0.95% | -0.0262 | 0.0908 | 0.2786 | 1.0000 | Welch p=0.2752; MWU p=0.9189 |
| Order Frequency | Total delivered orders per assigned customer | 4.0714 | 4.2006 | 0.1292 | +3.17% | 0.0657 | 0.1916 | 7.519e-05 | 6.015e-04 | Welch p=0.0001; MWU p=0.0177 |
| AOV (Conditional) | Night AOV (gross GMV / night order) | 474.5427 | 475.5359 | 0.9932 | +0.21% | -4.3258 | 6.1169 | 0.7121 | 1.0000 | Delta-method p=0.7081 |
| AOV (Conditional) | Day AOV (gross GMV / day order) | 574.0347 | 576.5433 | 2.5086 | +0.44% | -0.2638 | 5.3574 | 0.0807 | 0.5647 | Delta-method p=0.0800 |
| AOV (Conditional) | Overall AOV (gross GMV / order) | 558.1477 | 558.5882 | 0.4405 | +0.08% | -2.1020 | 3.0895 | 0.7394 | 1.0000 | Delta-method p=0.7372 |
| Contribution Margin | Night CM per assigned customer (after alloc store cost) | -7.2620 | -26.6898 | -19.4278 | +267.53% | -20.8834 | -18.0516 | 7.302e-164 | 8.032e-163 | Welch p=5.102e-166; MWU p=4.728e-114 |
| Contribution Margin | Night CM per assigned customer (PRE fixed store cost) | 38.4422 | 25.7081 | -12.7341 | -33.13% | -14.3087 | -11.1411 | 2.244e-55 | 2.244e-54 | Welch p=7.309e-54 |
| Contribution Margin | Day CM per assigned customer | 323.6758 | 328.6572 | 4.9814 | +1.54% | -0.9585 | 10.7558 | 0.0997 | 0.5983 | Welch p=0.1019 |
| Contribution Margin | Overall CM per assigned customer (night + day) | 316.4138 | 301.9674 | -14.4464 | -4.57% | -20.5831 | -8.4971 | 2.827e-06 | 2.545e-05 | Welch p=0.0000 |
| Contribution Margin | Contribution margin per night order | -11.1702 | -35.7434 | -24.5733 | +219.99% | -26.2172 | -23.0287 | 4.913e-200 | 5.895e-199 | Delta-method p=1.092e-203 |

### Q12 Final Readout

- **Treatment (`free_delivery`):** `0.7467` night orders/user (`15,754` / `21,098`)
- **Control (`control`):** `0.6501` night orders/user (`13,589` / `20,902`)
- **Absolute Lift:** **`+0.0966` orders/user** (95% bootstrap CI: `[+0.0667, +0.1262]`)
- **Relative Lift:** **`+14.85%`** (95% bootstrap CI: `[+10.03%, +19.82%]`)
- **Significance:** `p = 1.764e-10` (Welch `t = 6.391`, `p = 1.661e-10`; Mann-Whitney U `p = 1.605e-02`)

### Customer-Level Totals by Group (Post-Launch, 8 Weeks)

| experiment_group | assigned_users | night_buyers | any_buyers | night_orders | day_orders | total_orders | night_gmv | night_delivery_fee | night_cm_pre_store_inr | night_cm_inr | day_cm_inr | total_cm_inr | implied_waived_night_fee_inr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| control | 20902 | 4426 | 18698 | 13589.0 | 71512.0 | 85101.0 | 6,448,561.05 | 339,725.00 | 803,518.29 | -151,791.18 | 6,765,471.76 | 6,613,680.58 | 0.00 |
| free_delivery | 21098 | 4542 | 18882 | 15754.0 | 72871.0 | 88625.0 | 7,491,593.21 | 0.00 | 542,388.66 | -563,101.87 | 6,934,009.79 | 6,370,907.93 | 393,850.00 |

### Exploratory Per-City Q12 Breakdown

| city | control_n | treat_n | ctrl_night_ord_per_user | treat_night_ord_per_user | abs_diff | rel_lift_pct | ci_95_low | ci_95_high | p_value |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 7119 | 7255 | 0.6646 | 0.7359 | 0.0713 | 10.74 | 0.0213 | 0.1236 | 0.0058 |
| Gurugram | 3798 | 3729 | 0.628 | 0.7654 | 0.1374 | 21.88 | 0.0676 | 0.207 | 0.00012 |
| Hyderabad | 3731 | 3727 | 0.6449 | 0.7124 | 0.0675 | 10.47 | -0.0014 | 0.1364 | 0.05295 |
| Mumbai | 6254 | 6387 | 0.6503 | 0.7681 | 0.1178 | 18.12 | 0.0637 | 0.1724 | 2e-05 |

---

## 3. Novelty-Effect Analysis (Weeks 9–16, Full `n = 42,000` Denominator Every Week)

| week_num | week_start | week_end | ctrl_ord_per_user | treat_ord_per_user | ord_diff | ord_rel_lift_pct | ord_p_value | ctrl_conv_pct | treat_conv_pct | conv_diff_pp | ctrl_aov_inr | treat_aov_inr | ctrl_cm_per_user_inr | treat_cm_per_user_inr | cm_diff_per_user_inr | cm_p_value |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 9 | 2026-09-28 | 2026-10-04 | 0.07937 | 0.1084 | 0.02903 | 36.57 | 0.0 | 6.612 | 8.574 | 1.962 | 463.49 | 472.9 | -0.589 | -3.427 | -2.837 | 0.0 |
| 10 | 2026-10-05 | 2026-10-11 | 0.07889 | 0.10034 | 0.02145 | 27.19 | 0.0 | 6.746 | 8.143 | 1.397 | 481.89 | 479.88 | -0.648 | -3.364 | -2.716 | 0.0 |
| 11 | 2026-10-12 | 2026-10-18 | 0.08511 | 0.09536 | 0.01025 | 12.05 | 0.00298 | 7.085 | 7.669 | 0.584 | 475.05 | 472.81 | -0.733 | -3.236 | -2.503 | 0.0 |
| 12 | 2026-10-19 | 2026-10-25 | 0.07904 | 0.09044 | 0.0114 | 14.42 | 0.00037 | 6.746 | 7.484 | 0.738 | 472.08 | 475.26 | -1.123 | -3.413 | -2.29 | 0.0 |
| 13 | 2026-10-26 | 2026-11-01 | 0.08014 | 0.0883 | 0.00817 | 10.19 | 0.01201 | 6.784 | 7.313 | 0.529 | 474.59 | 476.59 | -1.052 | -3.43 | -2.377 | 0.0 |
| 14 | 2026-11-02 | 2026-11-08 | 0.08148 | 0.09167 | 0.01019 | 12.51 | 0.00185 | 6.889 | 7.541 | 0.652 | 476.86 | 478.64 | -0.947 | -3.252 | -2.304 | 0.0 |
| 15 | 2026-11-09 | 2026-11-15 | 0.08186 | 0.08797 | 0.00611 | 7.47 | 0.06268 | 6.77 | 7.19 | 0.421 | 473.59 | 472.2 | -1.13 | -3.36 | -2.229 | 0.0 |
| 16 | 2026-11-16 | 2026-11-22 | 0.08425 | 0.08423 | -2e-05 | -0.03 | 0.99398 | 7.167 | 6.925 | -0.242 | 478.51 | 476.13 | -1.038 | -3.208 | -2.17 | 0.0 |

### Formal Group × Week Interaction & Trend Tests (Customer-Clustered)

| outcome | control_weekly_slope | control_slope_p | treat_weekly_slope | treat_slope_p | interaction_slope_diff | interaction_slope_ci_95 | interaction_slope_p | early_w9_10_vs_late_w15_16_diff | early_vs_late_ci_95 | early_vs_late_p | h1_w9_12_vs_h2_w13_16_diff | h1_vs_h2_p | omnibus_7df_wald_chi2 | omnibus_7df_wald_p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| night_orders_per_customer | 0.000466 | 0.1204 | -0.002908 | 0.0 | -0.003375 | [-0.004225, -0.00251] | 0.0 | -0.02219 | [-0.02803, -0.01653] | 0.0 | -0.01192 | 0.0 | 67.2637 | 0.0 |
| night_conversion_rate | 0.000411 | 0.07468 | -0.002008 | 0.0 | -0.002419 | [-0.003078, -0.00179] | 0.0 | -0.01591 | [-0.02011, -0.01159] | 0.0 | -0.0083 | 0.0 | 65.4157 | 0.0 |
| night_cm_per_customer_inr | -0.072905 | 3e-05 | 0.017721 | 0.43665 | 0.090625 | [0.035137, 0.145865] | 0.00143 | 0.57705 | [0.23812, 0.93276] | 0.00123 | 0.31627 | 0.01587 | 11.5321 | 0.11704 |
| night_cm_pre_store_per_customer_inr | 0.040951 | 0.08028 | -0.095077 | 0.0 | -0.136028 | [-0.197391, -0.075348] | 1e-05 | -0.91328 | [-1.31016, -0.50556] | 1e-05 | -0.44947 | 0.00159 | 25.6856 | 0.00057 |

---

## 4. Methodology & Limitations

1. **Intention-to-Treat (ITT):** All `42,000` assigned customers are retained in denominators for conversion, frequency, and CM-per-assigned-user metrics (`0`-order users contribute `0`).
2. **Cluster-Robust Inference:** Conditional metrics (`AOV`, `CM/order`) and weekly novelty interaction slopes operate strictly at the **customer cluster** level — never naively treating repeated orders as independent observations.
3. **Multiple Testing:** Primary endpoint (`Q12`) is evaluated unadjusted at `α = 0.05`. The 12 secondary metrics report Holm-Bonferroni adjusted p-values.
4. **Shared Fixed Store-Night Costs:** In `night_cm_per_customer_inr`, the `₹2,300/store-night` cost is allocated evenly across *all* orders (both `control` and `free_delivery`) placed on that store-night. Therefore, **`night_cm_pre_store_per_customer_inr`** is reported alongside it to isolate the *incremental* variable-margin impact of waiving the `₹25` fee when dark stores are already open.
5. **Known Data Limitations:**
   - **No daytime fixed store costs** are provided in `cost_sheet.json`.
   - **Treatment scope:** `free_delivery` waives only the **`₹25` night delivery fee** (`00:00–03:59 IST`); daytime orders remain `₹15` for both groups.
   - **No SKU/item-level data** (`items.csv` absent) — cannot observe basket-composition changes directly.
   - **8-week horizon:** Long-run habit formation beyond Week 16 cannot be directly verified.
   - **SUTVA / interference caveat:** Shared dark-store capacity and riders across both groups could introduce minor interference (e.g., SLA/on-time pressure).

---

## 5. Independent Validation (19/19 PASS)

| check | actual | expected | status |
| --- | --- | --- | --- |
| total_assigned_customers_42000 | 42000 | 42000 | PASS |
| unique_customer_ids_42000 | 42000 | 42000 | PASS |
| treat_control_counts_exact | 21098/20902 | 21098/20902 | PASS |
| zero_order_customers_included | 4420 | 4420 | PASS |
| no_duplicate_orders_in_fact | 0 | 0 | PASS |
| no_refund_rows_in_fact_orders | 0 | 0 | PASS |
| no_pre_launch_night_orders | 0 | 0 | PASS |
| no_date_boundary_leakage | 0 | 0 | PASS |
| no_refund_orig_date_leakage | 0 | 0 | PASS |
| unallocated_store_night_cost_zero | 0.0 | 0.0 | PASS |
| night_orders_reconcile_to_fact | 29343 | 29343 | PASS |
| day_orders_reconcile_to_fact | 144383 | 144383 | PASS |
| night_cm_reconciles_to_fact | -714893.05 | -714893.05 | PASS |
| day_cm_reconciles_to_fact | 13699481.55 | 13699481.55 | PASS |
| weekly_night_orders_sum_matches | 29343 | 29343 | PASS |
| weekly_denominators_all_42000 | 336000 | 336000 | PASS |
| bootstrap_seed_reproducibility | 0.066741 | 0.066741 | PASS |
| q1_to_q11_untouched | True | True | PASS |
| prior_layers_unchanged | True | True | PASS |
