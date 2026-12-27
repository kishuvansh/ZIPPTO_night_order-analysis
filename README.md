# Zippto Night Owl Analytics

End-to-end data engineering, unit-economics, causal A/B experimentation, and business intelligence solution evaluating Zippto's **midnight-to-4:00 AM IST** grocery delivery launch and randomized **free-delivery experiment** across Bengaluru, Mumbai, Gurugram, and Hyderabad.

---

## A. Project Overview

Zippto, a 10-minute grocery delivery platform, launched **midnight-to-4:00 AM IST** delivery across 4 cities on **28 September 2026** (Week 9 of a 16-week observation window: **3 August – 22 November 2026**) and waived the **₹25 night delivery fee** for a random half of customers (`free_delivery` vs `control`).

**Objectives:**
- Audit, clean, and reconcile ~340,000 raw order rows with real-world data issues (mixed UTC/IST timestamps, cross-format duplicates, 13 city spellings, `+6 h`-lagged partial refunds, and test orders).
- Evaluate unit economics and contribution margin by city, hour band, and store-night fixed cost.
- Answer all **12 business questions** reproducibly in SQL and Python.
- Run a statistically rigorous **customer-level A/B experiment readout** (including baseline balance, Holm-Bonferroni correction, and 8-week trend attenuation analysis).
- Deliver a **5-page interactive Streamlit BI dashboard** backed by lightweight curated Parquet artifacts.

---

## B. Repository Structure

```text
zippto_project/
├── .gitignore                        # Excludes raw CSVs, DuckDB, caches, secrets, scratch files
├── .streamlit/config.toml            # Light theme & headless server config
├── requirements.txt                  # Pinned Python dependencies
├── ACCIOjobs.md                      # Challenge brief
├── README.md                         # Project documentation & reproduction guide
├── Notebooks/
│   └── zippto_data_audit.ipynb       # Milestone 0: Read-only profiling & stack assessment
├── dashboard/
│   ├── app.py                        # Streamlit entrypoint & sidebar navigation
│   ├── config.py                     # Design palette, INR/% formatting helpers
│   ├── data_loader.py                # Dual-source loader (local DuckDB or cloud Parquet)
│   ├── components/
│   │   ├── charts.py                 # Unified Plotly theme (Inter + Noto Sans for ₹)
│   │   ├── filters.py                # Global sidebar filters & exact additive cube slicing
│   │   └── ui.py                     # Hero headers, KPI cards, callouts, CSV exports
│   └── views/
│       ├── p1_executive_overview.py  # Executive Overview
│       ├── p2_unit_economics.py      # Unit Economics & Profitability
│       ├── p3_experiment.py          # Free Delivery Experiment
│       ├── p4_behaviour_ops.py       # Behaviour & Operations
│       └── p5_data_quality.py        # Data Quality, Audit & Methodology (Q1–Q12)
├── data/
│   ├── marts_parquet/                # 22 curated ZSTD Parquet exports (3.687 MiB) + manifest.json
│   └── zippto.duckdb                 # Local DuckDB warehouse (152.51 MiB, gitignored)
├── scripts/
│   ├── ingest_raw.py                 # Milestone 1: Lossless raw load + SHA-256 checksums
│   ├── run_staging_pipeline.py       # Milestone 2: Staging SQL runner + 36 DQ checks
│   ├── run_marts_pipeline.py         # Milestone 3: Marts SQL runner + 29 Python cross-checks
│   ├── run_experiment_analysis.py    # Milestone 4: A/B stats + 8-week trend tests + Q12
│   ├── export_dashboard_parquet.py   # Milestone 5: Read-only Parquet bundle exporter
│   └── validate_dashboard.py         # Milestone 5: 54-check DuckDB <-> Parquet parity suite
├── sql/
│   ├── 01_staging/
│   │   ├── 01_stg_dimensions.sql
│   │   ├── 02_stg_orders_standardized.sql
│   │   ├── 03_dup_resolution.sql
│   │   ├── 04_stg_order_events.sql
│   │   └── 05_dq_validation.sql
│   ├── 02_marts/
│   │   ├── 01_dimensions.sql
│   │   ├── 02_facts_and_store_nights.sql
│   │   ├── 03_order_economics.sql
│   │   └── 04_summary_marts.sql
│   └── 03_questions/
│       └── 01_business_questions.sql
├── logs/
│   ├── ingestion_log.json            # Raw load audit & SHA-256 hashes (tracked from M1)
│   ├── dashboard_validation.json     # 54/54 parity validation output
│   ├── staging_reports/              # Structured DQ, TS, city & dedup reports
│   ├── marts_reports/                # Structured economics & cross-check outputs
│   └── experiment_reports/           # Experiment JSON/CSV summaries read by dashboard
└── reports/
    ├── milestone2_staging_report.md
    ├── milestone3_marts_report.md
    ├── milestone4_experiment_report.md
    └── milestone5_dashboard_report.md
```

---

## C. Technology Stack

| Technology | Role |
| :--- | :--- |
| **Python 3.13** | Pipeline orchestration, statistical inference, validation, and dashboard runtime |
| **SQL (DuckDB dialect)** | All staging transformations, star-schema marts, unit economics, and Q1–Q11 queries |
| **DuckDB (`1.5.1`)** | Zero-server local analytical warehouse (`raw` → `stg` → `audit` → `mart`) |
| **Pandas / NumPy** | Independent cross-validation, data shaping, and vectorized customer bootstrap |
| **SciPy (`1.16.1`)** | Chi-square randomisation checks, Welch t-tests, Mann-Whitney U, and Wald tests |
| **Parquet (ZSTD)** | Compact, typed deployment layer (`3.687 MiB` vs `152.51 MiB` DuckDB) |
| **Streamlit (`1.58.0`)** | 5-page interactive web dashboard |
| **Plotly (`6.6.0`)** | Interactive charts, waterfalls, heatmaps, hover tooltips, and effect plots |

---

## D. Architecture and Data Pipeline

```mermaid
flowchart LR
    RAW["Raw Source Files\nzippto_dataset/ (gitignored)\nCSV + JSON"] --> ING["1. Ingestion\nscripts/ingest_raw.py\nraw.* (all_varchar=true)"]
    ING --> STG["2. Cleaning & Staging\nsql/01_staging/01..05\nstg.* + audit.* (36/36 DQ PASS)"]
    STG --> MART["3. Analytical Marts\nsql/02_marts/01..04\nmart.* (29/29 checks PASS)"]
    MART --> Q["4. Q1–Q11 SQL\nsql/03_questions/01_business_questions.sql"]
    MART --> EXP["5. A/B Experiment Stats\nscripts/run_experiment_analysis.py\nQ12 + mart.exp_* + logs/experiment_reports/"]
    MART --> PQ["6. Parquet Export\nscripts/export_dashboard_parquet.py\ndata/marts_parquet/ (3.687 MiB)"]
    EXP --> PQ
    PQ --> APP["7. Streamlit Dashboard\ndashboard/app.py\n(DuckDB local / Parquet cloud)"]
```

**Public Repository Boundary:** Original raw CSV datasets (`zippto_dataset/`) and the generated local DuckDB database (`data/zippto.duckdb`) are **strictly excluded** from GitHub. The curated Parquet exports in `data/marts_parquet/` and compact JSON/CSV summaries in `logs/experiment_reports/` are included so Streamlit Community Cloud can serve the full interactive dashboard with zero runtime dependency on raw files.

---

## E. Recreating the Results

1. **Clone & install dependencies:**
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Place authorized raw dataset:**  
   Download and extract `zippto_night_owl_v1.zip` into `zippto_dataset/`:
   `https://github.com/neeraj0786/aiopen-r2-datasets/releases/download/v1/zippto_night_owl_v1.zip`
3. **Run the full pipeline in order:**
   ```bash
   # Step 1: Lossless raw load into data/zippto.duckdb + SHA-256 audit
   python3 scripts/ingest_raw.py

   # Step 2: Run sql/01_staging/01..05 + 36 automated DQ checks
   python3 scripts/run_staging_pipeline.py

   # Step 3: Run sql/02_marts/01..04 + sql/03_questions/01_business_questions.sql + 29 Python cross-checks
   python3 scripts/run_marts_pipeline.py

   # Step 4: Run free-delivery A/B experiment stats (seed=42, 5,000 bootstrap draws) + update Q12
   python3 scripts/run_experiment_analysis.py

   # Step 5: Export curated ZSTD Parquet bundle to data/marts_parquet/
   python3 scripts/export_dashboard_parquet.py

   # Step 6: Verify 54/54 DuckDB <-> Parquet KPI parity
   python3 scripts/validate_dashboard.py
   ```
4. **Run the dashboard locally:**
   ```bash
   streamlit run dashboard/app.py
   # Optional: test exact cloud Parquet mode locally
   ZIPPTO_DATA_SOURCE=parquet streamlit run dashboard/app.py
   ```

---

## F. Key Engineering and Analytical Decisions

1. **DuckDB with lossless bronze load (`all_varchar=true`):** Preserves raw whitespace (`'bengaluru '`), mixed ISO/naive timestamps, and source strings untouched in `raw.*` before typed transformations in `stg.*`.
2. **Session-timezone-independent UTC → IST conversion:** All `102,224` raw `legacy_pos` rows ending in `Z` are converted via `TRY_CAST(created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata'`. Naive `app` timestamps are interpreted directly as IST.
3. **Post-standardisation deduplication:** Duplicate `order_id`s are compared *after* timestamp and city standardisation across all 13 business-critical fields (`1,133` exact + `2,569` cross-format duplicates = `3,702` extra copies removed, `0` conflicts).
4. **Refund attribution to original orders:** All `10,005` unique `-R` refund rows carry an exact `+6.00 h` lag. For Q2, Q6, and Q9, refunds are attributed to the **original order's timestamp & city** (preventing `2,946` evening refunds from leaking into night and `36` Sunday-evening refunds from leaking onto `2026-11-23`). Actual refund event timestamps remain preserved separately.
5. **Contribution-margin formula (no discount double-counting):** `Net Revenue = 0.22 × (GMV − discount − refund_gmv_abs) + delivery_fee` minus hourly rider cost (`₹58` night, `₹42` shoulder, `₹34` day), `₹7` packaging, and night store-night fixed cost.
6. **Complete store-night fixed-cost calendar:** Built via `dim_stores CROSS JOIN dim_date` (`16` night-enabled stores × `56` post-launch nights = `896` store-nights × `₹2,300` = **`₹20,60,800`**), ensuring any zero-order store-nights retain full fixed costs.
7. **Customer-level ITT experiment inference:** All `42,000` assigned users (including zero-order users) are retained in conversion, frequency, and CM-per-user denominators. Skewed counts/CM and clustered ratios (`AOV`, `CM/order`) use a 5,000-draw customer-level bootstrap (`seed = 42`), with Holm-Bonferroni adjustment across secondary tests.
8. **8-week weekly trend evaluation:** Tracks all 8 post-launch weeks (`2026-09-28` to `2026-11-22`) with customer-level linear slopes and an omnibus 7-df cluster-robust Wald test.

---

## G. All 12 Business Questions and Final Validated Results

| # | Business Question | Validated Result |
| :-: | :--- | :--- |
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| **Q2** | Net GMV (GMV − refunds) by city since launch, ranked | **1. Bengaluru: ₹32,123,771.74** \| **2. Mumbai: ₹29,164,027.49** \| **3. Gurugram: ₹17,017,372.66** \| **4. Hyderabad: ₹16,815,852.52** |
| **Q3** | Night share of orders since launch (%) | **16.89%** (`29,343 / 173,726`) |
| **Q4** | Average order value (gross GMV) since launch | **Night: ₹475.08** \| **Day: ₹575.30** |
| **Q5** | On-time % (`delivered ≤ promised`) since launch | **Night: 80.31%** (15-min SLA) \| **Day: 66.58%** (10-min SLA) |
| **Q6** | Contribution margin per order since launch | **Night: −₹24.36** (variable: `+₹45.87`) \| **Day: +₹94.88** *(variable only)* |
| **Q7** | City with most negative night CM per order | **Hyderabad (−₹54.67/order)** *(total loss: Gurugram −₹2.80 L vs Hyderabad −₹2.77 L)* |
| **Q8** | Night repeat buyer rate (2+ ÷ ≥1 night order post-launch) | **85.72%** (`7,687 / 8,968`) |
| **Q9** | Refund rate (`refunded GMV / gross GMV`) since launch | **Night: 2.72%** \| **Day: 1.81%** |
| **Q10** | Duplicate order rows removed | **3,702** (`3,562` base + `123` refund + `17` test) |
| **Q11** | Raw rows stamped in UTC | **102,224** (`legacy_pos`, `30.04%` of raw rows) |
| **Q12** | Night orders/assigned user (`free_delivery` vs `control`) | **`free_delivery`: 0.7467** \| **`control`: 0.6501** \| **Lift: +14.85%** (`p = 1.76e−10`, 95% CI `[+10.03%, +19.82%]`) |

---

## H. Key Findings and Business Recommendations

- **Descriptive — Unit Economics & Density:** Night delivery is **variable-margin positive** in every city (`+₹44.85` to `+₹47.12`/order before fixed store costs), but **loss-making overall** (`−₹24.36/order`, total `−₹7.15 L`) once the `₹2,300/store-night` fixed cost is allocated. **Bengaluru (`−₹4.69/order`)** and **Mumbai (`−₹12.34/order`)** are close to break-even; **Gurugram (`−₹53.49/order`)** and **Hyderabad (`−₹54.67/order`)** have the weakest per-order economics due to lower order density (~23 median orders/store-night vs ~45 in Bengaluru).
- **Descriptive — Repeat Behaviour:** **85.72%** of night buyers placed 2+ night orders during the 8-week post-launch period (`86.3%` also shop during the day), though this does not establish a sustained multi-month habit.
- **Causal — Free-Delivery Experiment:**
  - Pooled night orders/user rose **`+14.85%`** (`p = 1.76e−10`), **but** night conversion moved only `+0.35 pp` (Holm `p = 1.00`, not significant).
  - The treatment effect **weakened sharply over time**: from **`+36.57%` in Week 9** to **`−0.03%` (`p = 0.994`, no detectable difference) in Week 16** (omnibus 7-df Wald `χ² = 67.26`, `p < 10⁻¹⁰`).
  - Free delivery **reduced variable (pre-store) night CM per assigned customer by `−₹12.73` (`−33.13%`)** because `₹3,93,850` in waived `₹25` fees outweighed incremental order margin.
- **Recommendations:**
  1. **Discontinue unrestricted free night delivery** — the effect attenuated to zero while destroying variable margin.
  2. **Consolidate night store footprint in low-density cities** (Gurugram & Hyderabad) rather than keeping all 16 stores open overnight.
  3. **Protect and scale density in Bengaluru & Mumbai** where night economics are closest to break-even.

---

## I. Limitations

- **No daytime fixed store costs:** `cost_sheet.json` provides *incremental night* store costs (`₹2,300`) only — Day CM (`+₹94.88`) and Night CM (`−₹24.36`) are **not** an apples-to-apples profitability comparison.
- **Limited post-launch horizon:** Only 8 post-launch weeks (`28 Sep – 22 Nov 2026`); long-term behavior beyond Week 16 cannot be observed.
- **Repeat-buyer rate interpretation:** Measures repeat ordering within the 8-week window, not necessarily a durable multi-month habit.
- **Shared store/rider interference (SUTVA):** Both experiment arms share the same 16 night-enabled stores and rider pool; pre-store CM per assigned user is reported alongside post-store CM.
- **Absent optional tables:** `items.csv` and `promos.csv` mentioned in the brief are not present in the released dataset (`zippto_dataset` v1.1).

---

## J. Live Dashboard and Deployment

- **Live Dashboard URL:** *Pending deployment on Streamlit Community Cloud (not yet published).*
- **Local run:** `streamlit run dashboard/app.py` (reads `data/zippto.duckdb` when present, or `data/marts_parquet/` when deployed).
- **Streamlit Community Cloud setup:**
  1. Push this repository to GitHub (`main` branch).
  2. Open [share.streamlit.io](https://share.streamlit.io) → **New app**.
  3. Select the repository, branch **`main`**, and main file path **`dashboard/app.py`**.
  4. No secrets or environment variables are required.
