# Milestone 5 — Interactive Streamlit Dashboard & Deployment Validation Report

**Status:** Local build & automated validation **PASS** (`54/54` DuckDB↔Parquet parity checks, `10/10` Streamlit `AppTest` page/mode checks).  
**Live Local URL:** `http://localhost:8501`  
**Cloud Deployment Status:** Ready to deploy to Streamlit Community Cloud (`dashboard/app.py`); **not yet pushed/deployed live**.

---

## 1. Architecture & Dual-Source Portability

- **Local mode (`duckdb`):** Reads read-only from `data/zippto.duckdb` (`152.51 MiB`, gitignored).
- **Cloud mode (`parquet`):** Reads from `data/marts_parquet/*.parquet` (**22 ZSTD-compressed files, 3.687 MiB total**, Git-tracked).
- **Exact additive slicing:** `agg_order_cube.parquet` (`17,099` rows, `962.4 KiB`) preserves additive numerators across `week_num × city × hour_band × hour × day_night × experiment_group × store_id`, ensuring global filters never introduce duplicate counts or approximation errors.
- **Zero hardcoded paths:** All file resolution uses `Path(__file__).resolve().parent.parent` (verified by automated check).
- **Zero M1–M4 modifications:** DuckDB database read with `read_only=True` throughout `export_dashboard_parquet.py`, `data_loader.py`, and `validate_dashboard.py`.

---

## 2. Pages Implemented (`dashboard/views/`)

| Page | File | Core Visuals & Interactivity |
| :--- | :--- | :--- |
| **1. Executive Overview** | `p1_executive_overview.py` | 8 KPI cards w/ tooltips & semantic badges, Day vs Night weekly trend switcher (Orders/GMV/CM), city GMV & night CM bar charts, CSV export, dynamically computed executive findings |
| **2. Unit Economics** | `p2_unit_economics.py` | Interactive CM Waterfall (Active Slice / Night / Day) + GMV bridge table, Pre- vs Post-Store city comparison, City × Hour-Band metric-switching heatmap (5 metrics), store-night fixed-cost bar chart, clearly labeled theoretical break-even simulator + CSV export |
| **3. Free Delivery Experiment** | `p3_experiment.py` | SRM/balance overview + expandable covariate table, Q12 hero KPIs, exploratory per-city Q12 lift chart, **8-week novelty decay line + lift bars** (switchable: Orders/Conversion/CM) w/ Wald & slope stats, Holm-adjusted secondary effect plots, ₹3.94L waived-fee financial trade-off |
| **4. Behaviour & Operations** | `p4_behaviour_ops.py` | Two tabs: (a) Customer Behaviour (night repeat rate, frequency histogram, Day/Night segment split, searchable/paginated customer explorer + CSV export); (b) Operations (SLA on-time %, delivery time, refund rate, hourly orders vs rider-cost dual-axis chart, City×Hour on-time heatmap, delivered-minutes distribution, store density) |
| **5. Data Quality & Methodology** | `p5_data_quality.py` | DQ hero KPIs, **searchable Q1–Q12 expandable accordion with SQL queries + CSV export**, exact 340,249 row reconciliation chart, 9 non-canonical city spellings chart, expandable ingestion/dedup/timestamp/36-check DQ tables, methodology & dataset limitations |

---

## 3. Automated Validation Summary

- **DuckDB ↔ Parquet Parity Suite (`scripts/validate_dashboard.py`):** **`54 / 54 PASS`**
  - All `22` table schemas and exact row counts match.
  - All `11` additive cube sums match (`tol ≤ 0.05`).
  - All Milestone 3 & 4 KPIs verified (`Q1=316,981`, `Q2=₹95,121,024.41`, `Q3=16.89%`, `Q4=₹475.08 / ₹575.30`, `Q5=80.31% / 66.58%`, `Q6=−₹24.36 / ₹94.88`, `Q8=85.72%`, `Q9=2.72% / 1.81%`, `Store cost=₹2,060,800.00`, `Q12=+14.85%`, `W9=+36.57%`, `W16=−0.03%`).
  - Zero hardcoded `/Users/` or `C:\` paths inside `dashboard/`.
  - Parquet bundle size **`3.687 MiB`** (`< 10 MiB` threshold).
- **Streamlit `AppTest` Smoke Tests:** Passed across all 5 pages, global filters, reset button, radio switchers, and Q12 search in **both** `duckdb` and `parquet` modes (`0` exceptions, `0` errors).
- **Deprecation cleanup:** Updated all `use_container_width=True` calls to `width="stretch"` and removed redundant `enableCORS=false` from `.streamlit/config.toml`.

---

## 4. Visual Screenshot Status (Pending User Chrome Remote Debugging)

Automated Chrome DevTools visual inspection could not connect because Chrome remote debugging is currently disabled (`DevToolsActivePort` not found at `/Users/vansh/Library/Application Support/Google/Chrome/DevToolsActivePort`), and `playwright` / `selenium` / `kaleido` are not installed.

**Recommended next step for screenshots:**
1. Open **`http://localhost:8501`** directly in your browser (server is running locally right now!) to inspect all 5 pages visually and take screenshots for your submission report — OR enable Chrome remote debugging (`chrome://inspect/#remote-debugging`) and I can run the browser subagent to capture & review all 5 pages automatically.

---

## 5. Remaining Steps Before Public Live URL

1. Review the dashboard locally at `http://localhost:8501` (both desktop & narrow mobile width).
2. Commit & push the updated repository (including `dashboard/`, `.streamlit/config.toml`, `requirements.txt`, `data/marts_parquet/`, `scripts/`, `reports/`, `logs/` — keeping `data/zippto.duckdb`, `zippto_dataset/`, and `personalcheck/` ignored).
3. Deploy on **Streamlit Community Cloud** (`share.streamlit.io`, main file `dashboard/app.py`), verify live KPIs, then proceed to **Milestone 6 (1-page CFO Decision Memo)**.
