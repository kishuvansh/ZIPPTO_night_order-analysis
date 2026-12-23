"""Orchestrate the Milestone 2 DuckDB staging & data-quality pipeline.

- Executes modular SQL files in sql/01_staging/ in deterministic order.
- Never modifies zippto_dataset/ source files or raw.* / meta.* tables.
- Verifies raw table row counts & source file SHA-256 checksums before/after.
- Writes structured JSON reports to logs/staging_reports/ and a grounded
  Markdown summary to reports/milestone2_staging_report.md.
- Safe to re-run (idempotent).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "zippto.duckdb"
SQL_DIR = PROJECT_ROOT / "sql" / "01_staging"
INGEST_LOG_PATH = PROJECT_ROOT / "logs" / "ingestion_log.json"
REPORT_DIR = PROJECT_ROOT / "logs" / "staging_reports"
MD_REPORT_PATH = PROJECT_ROOT / "reports" / "milestone2_staging_report.md"

SQL_FILES = [
    "01_stg_dimensions.sql",
    "02_stg_orders_standardized.sql",
    "03_dup_resolution.sql",
    "04_stg_order_events.sql",
    "05_dq_validation.sql",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def df_to_md(df) -> str:
    """Render a small DataFrame to a GitHub-flavored Markdown table without extra deps."""
    cols = [str(c) for c in df.columns]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = []
    for row in df.itertuples(index=False, name=None):
        rows.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
    return "\n".join([header, sep] + rows)


def fetch_records(con: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    df = con.execute(query).fetchdf()
    # Convert timestamps/decimals cleanly for JSON serialization
    return json.loads(df.to_json(orient="records", date_format="iso"))


def raw_table_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    tables = [
        r[0]
        for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'raw' ORDER BY 1;"
        ).fetchall()
    ]
    return {
        t: con.execute(f"SELECT COUNT(*) FROM raw.{t};").fetchone()[0]
        for t in tables
    }


def main() -> int:
    started_at = datetime.now(timezone.utc)
    if not DB_PATH.exists():
        print(f"ERROR: DuckDB database not found: {DB_PATH}", file=sys.stderr)
        return 1

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    MD_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Verify source files match Milestone 1 SHA-256 before running
    ingest_log = json.loads(INGEST_LOG_PATH.read_text(encoding="utf-8"))
    source_integrity_pre = all(
        sha256_file(PROJECT_ROOT / t["source_file"]) == t["source_sha256"]
        for t in ingest_log["tables"]
    )

    con = duckdb.connect(str(DB_PATH))
    con.execute("SET TimeZone = 'Asia/Kolkata';")
    pre_raw_counts = raw_table_counts(con)

    # Execute modular SQL scripts in order
    step_timings: list[dict] = []
    for fname in SQL_FILES:
        sql_path = SQL_DIR / fname
        if not sql_path.exists():
            print(f"ERROR: Missing SQL file: {sql_path}", file=sys.stderr)
            return 1
        sql_text = sql_path.read_text(encoding="utf-8")
        t0 = time.perf_counter()
        con.execute(sql_text)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        step_timings.append({"script": fname, "duration_ms": elapsed_ms})
        print(f"  [OK] {fname:36s} ({elapsed_ms:>7.1f} ms)")

    post_raw_counts = raw_table_counts(con)
    raw_tables_unchanged = pre_raw_counts == post_raw_counts

    # Collect staging table inventory
    stg_inventory = con.execute(
        """
        SELECT table_schema, table_name, table_type
        FROM information_schema.tables
        WHERE table_schema IN ('stg', 'audit')
        ORDER BY table_schema, table_name;
        """
    ).fetchall()
    table_counts = []
    for schema, name, ttype in stg_inventory:
        cnt = con.execute(f"SELECT COUNT(*) FROM {schema}.{name};").fetchone()[0]
        cols = len(con.execute(f"DESCRIBE {schema}.{name};").fetchall())
        table_counts.append(
            {"schema": schema, "table": f"{schema}.{name}", "rows": cnt, "cols": cols}
        )

    # Export structured JSON reports
    ts_records = fetch_records(con, "SELECT * FROM audit.timestamp_report;")
    city_records = fetch_records(con, "SELECT * FROM audit.city_report;")
    cross_city_records = fetch_records(con, "SELECT * FROM audit.cross_table_city_check;")
    recon_records = fetch_records(con, "SELECT * FROM audit.reconciliation_summary ORDER BY sort_order;")
    dq_records = fetch_records(con, "SELECT * FROM audit.dq_validation_results ORDER BY domain, check_name;")

    dup_summary = {
        "totals_by_decision": fetch_records(
            con,
            """
            SELECT resolution_decision, COUNT(*) AS dup_groups,
                   SUM(raw_record_count) AS raw_rows_involved,
                   SUM(raw_record_count - 1) AS extra_copies
            FROM audit.duplicate_order_resolution
            GROUP BY 1 ORDER BY 1;
            """,
        ),
        "by_raw_differing_fields": fetch_records(
            con,
            """
            SELECT raw_differing_fields, resolution_decision, COUNT(*) AS dup_groups,
                   SUM(raw_record_count - 1) AS extra_copies
            FROM audit.duplicate_order_resolution
            GROUP BY 1, 2 ORDER BY dup_groups DESC;
            """,
        ),
        "by_source_combination": fetch_records(
            con,
            """
            SELECT all_source_systems, representative_source_system, COUNT(*) AS dup_groups
            FROM audit.duplicate_order_resolution
            GROUP BY 1, 2 ORDER BY dup_groups DESC;
            """,
        ),
        "by_record_type": fetch_records(
            con,
            """
            SELECT
                CASE
                    WHEN order_id LIKE 'T%' THEN 'TEST_ORDER'
                    WHEN order_id LIKE '%-R' THEN 'REFUND_EVENT'
                    ELSE 'BASE_ORDER'
                END AS record_type,
                COUNT(*) AS dup_groups,
                SUM(raw_record_count - 1) AS extra_copies
            FROM audit.duplicate_order_resolution
            GROUP BY 1 ORDER BY dup_groups DESC;
            """,
        ),
        "sample_rows": fetch_records(
            con,
            """
            SELECT order_id, raw_record_count, representative_source_system,
                   representative_city_raw, raw_differing_fields, std_differing_fields,
                   resolution_decision
            FROM audit.duplicate_order_resolution
            WHERE raw_differing_fields != 'NONE (exact raw duplicate)'
            ORDER BY order_id
            LIMIT 10;
            """,
        ),
    }

    quarantine_count = con.execute("SELECT COUNT(*) FROM audit.quarantined_orders;").fetchone()[0]
    dq_failed = con.execute("SELECT COUNT(*) FROM audit.dq_validation_results WHERE status != 'PASS';").fetchone()[0]
    dq_total = len(dq_records)

    # Extra refund linkage audit metrics
    refund_audit = fetch_records(
        con,
        """
        SELECT
            COUNT(*) AS unique_refunds,
            SUM(CASE WHEN is_matched_refund THEN 1 ELSE 0 END) AS matched_refunds,
            SUM(CASE WHEN NOT is_matched_refund THEN 1 ELSE 0 END) AS unmatched_refunds,
            MIN(refund_lag_hours) AS min_lag_hours,
            MEDIAN(refund_lag_hours) AS median_lag_hours,
            MAX(refund_lag_hours) AS max_lag_hours,
            SUM(CASE WHEN refund_ratio = 1.0 THEN 1 ELSE 0 END) AS full_refunds,
            SUM(CASE WHEN refund_ratio < 1.0 THEN 1 ELSE 0 END) AS partial_refunds,
            SUM(CASE WHEN EXTRACT(HOUR FROM refund_created_at_ist) BETWEEN 0 AND 3
                      AND EXTRACT(HOUR FROM original_order_created_at_ist) NOT BETWEEN 0 AND 3
                     THEN 1 ELSE 0 END) AS refunds_spilling_into_night
        FROM stg.refund_events;
        """,
    )[0]

    # Save Markdown summary report using live DuckDB outputs
    ts_df = con.execute(
        """
        SELECT stage, timestamp_format, source_timezone, source_system, row_count,
               invalid_count, CAST(min_created_at_ist AS VARCHAR) AS min_ist,
               CAST(max_created_at_ist AS VARCHAR) AS max_ist
        FROM audit.timestamp_report ORDER BY stage, timestamp_format, source_system;
        """
    ).fetchdf()
    city_df = con.execute("SELECT * FROM audit.city_report;").fetchdf()
    cross_df = con.execute("SELECT * FROM audit.cross_table_city_check;").fetchdf()
    dup_dec_df = con.execute(
        """
        SELECT resolution_decision, COUNT(*) AS dup_groups,
               SUM(raw_record_count) AS raw_rows_involved,
               SUM(raw_record_count - 1) AS extra_copies
        FROM audit.duplicate_order_resolution GROUP BY 1 ORDER BY 1;
        """
    ).fetchdf()
    dup_diff_df = con.execute(
        """
        SELECT raw_differing_fields, resolution_decision, COUNT(*) AS dup_groups,
               SUM(raw_record_count - 1) AS extra_copies
        FROM audit.duplicate_order_resolution GROUP BY 1, 2 ORDER BY dup_groups DESC;
        """
    ).fetchdf()
    dup_src_df = con.execute(
        """
        SELECT all_source_systems, representative_source_system, COUNT(*) AS dup_groups
        FROM audit.duplicate_order_resolution GROUP BY 1, 2 ORDER BY dup_groups DESC;
        """
    ).fetchdf()
    recon_df = con.execute(
        "SELECT metric, category, row_count, notes FROM audit.reconciliation_summary ORDER BY sort_order;"
    ).fetchdf()
    dq_df = con.execute("SELECT * FROM audit.dq_validation_results ORDER BY domain, check_name;").fetchdf()
    tbl_df = con.execute(
        """
        SELECT table_schema || '.' || table_name AS table_name
        FROM information_schema.tables
        WHERE table_schema IN ('stg', 'audit')
        ORDER BY 1;
        """
    ).fetchdf()
    tbl_counts_rows = []
    for tname in tbl_df["table_name"]:
        rc = con.execute(f"SELECT COUNT(*) FROM {tname};").fetchone()[0]
        cc = len(con.execute(f"DESCRIBE {tname};").fetchall())
        tbl_counts_rows.append({"table_name": tname, "rows": rc, "cols": cc})
    import pandas as pd
    tbl_summary_df = pd.DataFrame(tbl_counts_rows)

    con.close()

    # Verify source files still identical post-run
    source_integrity_post = all(
        sha256_file(PROJECT_ROOT / t["source_file"]) == t["source_sha256"]
        for t in ingest_log["tables"]
    )
    overall_pass = (
        dq_failed == 0
        and raw_tables_unchanged
        and source_integrity_pre
        and source_integrity_post
    )

    finished_at = datetime.now(timezone.utc)
    run_id = started_at.strftime("%Y%m%dT%H%M%SZ")

    # Persist JSON artifacts
    (REPORT_DIR / "timestamp_report.json").write_text(json.dumps(ts_records, indent=2) + "\n", encoding="utf-8")
    (REPORT_DIR / "city_report.json").write_text(json.dumps({"city_report": city_records, "cross_table_consistency": cross_city_records}, indent=2) + "\n", encoding="utf-8")
    (REPORT_DIR / "duplicate_resolution_summary.json").write_text(json.dumps(dup_summary, indent=2) + "\n", encoding="utf-8")
    (REPORT_DIR / "reconciliation_summary.json").write_text(json.dumps(recon_records, indent=2) + "\n", encoding="utf-8")
    (REPORT_DIR / "dq_validation_results.json").write_text(json.dumps(dq_records, indent=2) + "\n", encoding="utf-8")

    run_log = {
        "run_id": run_id,
        "duckdb_version": duckdb.__version__,
        "database_path": str(DB_PATH.relative_to(PROJECT_ROOT)),
        "database_size_mib": round(DB_PATH.stat().st_size / (1024**2), 2),
        "started_at_utc": started_at.isoformat(),
        "finished_at_utc": finished_at.isoformat(),
        "overall_status": "PASS" if overall_pass else "FAIL",
        "source_files_unchanged_pre": source_integrity_pre,
        "source_files_unchanged_post": source_integrity_post,
        "raw_tables_unchanged": raw_tables_unchanged,
        "quarantined_rows": quarantine_count,
        "dq_checks_total": dq_total,
        "dq_checks_failed": dq_failed,
        "refund_audit": refund_audit,
        "step_timings": step_timings,
        "tables": table_counts,
    }
    (REPORT_DIR / "staging_run_log.json").write_text(json.dumps(run_log, indent=2) + "\n", encoding="utf-8")

    # Build Markdown documentation report
    md_text = f"""# Milestone 2 — Staging & Data Cleaning Report

**Run ID:** `{run_id}`  
**Database:** `data/zippto.duckdb` (`{run_log['database_size_mib']} MiB`, DuckDB `{duckdb.__version__}`)  
**Overall Status:** **`{run_log['overall_status']}`** (`{dq_total - dq_failed}/{dq_total}` validation checks passed)  
**Raw Layer Unchanged:** `{raw_tables_unchanged}` | **Source SHA-256 Unchanged:** `{source_integrity_post}`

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

{df_to_md(tbl_summary_df)}

---

## 3. Timestamp Standardisation Report

{df_to_md(ts_df)}

---

## 4. City Standardisation & Cross-Table Consistency

{df_to_md(city_df)}

### Cross-Table Consistency

{df_to_md(cross_df)}

---

## 5. Duplicate-Resolution Report

### Totals by Decision

{df_to_md(dup_dec_df)}

### By Raw Differing Fields

{df_to_md(dup_diff_df)}

### By Source-System Combination

{df_to_md(dup_src_df)}

---

## 6. Refund Linkage Summary

- Unique refund events: **{refund_audit['unique_refunds']}** (matched: **{refund_audit['matched_refunds']}**, unmatched: **{refund_audit['unmatched_refunds']}**)
- Refund lag (refund − original order): min **{refund_audit['min_lag_hours']} h**, median **{refund_audit['median_lag_hours']} h**, max **{refund_audit['max_lag_hours']} h**
- Full refunds (`ratio = 1.0`): **{refund_audit['full_refunds']}** | Partial refunds (`ratio < 1.0`): **{refund_audit['partial_refunds']}**
- Refunds spilling into `00:00–03:59 IST` from non-night base orders: **{refund_audit['refunds_spilling_into_night']}**

---

## 7. Before-and-After Reconciliation

{df_to_md(recon_df)}

---

## 8. Automated Data-Quality Validation ({dq_total - dq_failed}/{dq_total} PASS)

{df_to_md(dq_df)}
"""
    MD_REPORT_PATH.write_text(md_text, encoding="utf-8")

    # Console summary
    print(f"\nRun ID                  : {run_id}")
    print(f"Database                : {DB_PATH} ({run_log['database_size_mib']} MiB)")
    print(f"Overall status          : {run_log['overall_status']}")
    print(f"Raw tables unchanged    : {raw_tables_unchanged}")
    print(f"Source SHA-256 intact   : pre={source_integrity_pre}, post={source_integrity_post}")
    print(f"Quarantined rows        : {quarantine_count}")
    print(f"DQ validation checks    : {dq_total - dq_failed}/{dq_total} PASS")
    print(f"Reports written         : {REPORT_DIR} & {MD_REPORT_PATH}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
