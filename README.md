# Zippto Night Owl — Data Engineering & Analytics Pipeline

End-to-end analytics engineering project evaluating Zippto's **midnight-to-4:00 AM IST** grocery delivery launch (and free-delivery A/B experiment) across Bengaluru, Mumbai, Gurugram, and Hyderabad.

## Stack

- **Analytical Engine:** DuckDB (`1.5.1`)
- **Transformations:** Modular SQL (`raw` → `stg` → `audit` → `mart`)
- **Orchestration & Validation:** Python (`3.13`), Pandas, NumPy, SciPy
- **Audit / EDA:** Jupyter (`Notebooks/zippto_data_audit.ipynb`)

## Repository Structure

```text
zippto_project/
├── Notebooks/
│   └── zippto_data_audit.ipynb      # Milestone 0: Read-only audit & profiling
├── scripts/
│   ├── ingest_raw.py                # Milestone 1: Lossless raw CSV/JSON load into DuckDB
│   ├── run_staging_pipeline.py      # Milestone 2: Staging SQL runner + DQ validation
│   └── run_marts_pipeline.py        # Milestone 3: Marts SQL runner + Python cross-checks
├── sql/
│   ├── 01_staging/                  # Timestamp, city, dedup, event classification, DQ SQL
│   ├── 02_marts/                    # Dimensions, facts, store-night calendar, economics
│   └── 03_questions/                # Reusable Q1–Q11 business question SQL queries
├── reports/                         # Generated Markdown reports (M2, M3)
├── logs/                            # SHA-256 ingestion log & structured JSON audit outputs
├── data/                            # Local generated DuckDB DB (gitignored)
└── zippto_dataset/                  # Local raw source files v1.1 (gitignored)
```

## Excluded from Git (via `.gitignore`)

- `data/*.duckdb*` — generated local DuckDB database (`~152 MiB`, rebuilds in ~6 seconds).
- `zippto_dataset/` — raw source files (~38 MiB); download directly from the official release URL below.
- `personalcheck/` — personal scratch notebooks.
- `.env*`, `.streamlit/secrets.toml`, caches, `.ipynb_checkpoints/`, `.DS_Store`.

## Reproduction Steps

1. Download and extract the dataset (`zippto_night_owl_v1.zip`) into `zippto_dataset/`:
   `https://github.com/neeraj0786/aiopen-r2-datasets/releases/download/v1/zippto_night_owl_v1.zip`
2. Run the pipeline end-to-end (builds `data/zippto.duckdb` cleanly from scratch):
   ```bash
   python3 scripts/ingest_raw.py
   python3 scripts/run_staging_pipeline.py
   python3 scripts/run_marts_pipeline.py
   ```

## Progress

- [x] **Milestone 0:** Read-only data audit & stack assessment
- [x] **Milestone 1:** Lossless DuckDB raw ingestion + SHA-256 audit
- [x] **Milestone 2:** Staging & data cleaning pipeline (`36/36` DQ checks PASS, `0` quarantined)
- [x] **Milestone 3:** Analytical star-schema marts, unit economics, Q1–Q11 SQL (`29/29` independent checks PASS)
- [ ] **Milestone 4:** Free-delivery A/B experiment statistical analysis (Q12 + novelty/balance)
- [ ] **Milestone 5:** Interactive dashboard & CFO memo
