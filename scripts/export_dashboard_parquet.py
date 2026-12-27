"""Export curated, lightweight Parquet artifacts for Streamlit Cloud deployment.

Strictly READ-ONLY against data/zippto.duckdb:
- Never modifies raw.*, meta.*, stg.*, audit.*, or mart.* tables.
- Exports compact ZSTD-compressed Parquet files to data/marts_parquet/.
- Keeps total exported size small (~1-3 MiB) so Streamlit Community Cloud can
  serve the exact same validated KPIs as the local DuckDB warehouse.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "zippto.duckdb"
OUT_DIR = PROJECT_ROOT / "data" / "marts_parquet"

EXPORTS: dict[str, str] = {
    # Pre-aggregated exact additive cube for fast global cross-filtering
    "agg_order_cube": """
        SELECT
            e.week_num,
            e.since_launch,
            e.city,
            e.hour_band,
            e.hour_band_sort,
            e.order_hour_ist,
            e.is_night,
            e.day_night_band,
            e.experiment_group,
            e.store_id,
            COUNT(*) AS delivered_orders,
            SUM(CASE WHEN e.is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
            SUM(CASE WHEN e.has_refund THEN 1 ELSE 0 END) AS refunded_orders,
            SUM(CAST(e.gmv AS DOUBLE)) AS gmv,
            SUM(CAST(e.discount AS DOUBLE)) AS discount,
            SUM(CAST(e.refund_gmv_abs AS DOUBLE)) AS refund_gmv,
            SUM(CAST(e.net_gmv AS DOUBLE)) AS net_gmv,
            SUM(CAST(e.delivery_fee AS DOUBLE)) AS delivery_fee,
            SUM(e.gross_margin_before_refund_inr) AS gross_margin_before_refund_inr,
            SUM(e.refund_margin_reversal_inr) AS refund_margin_reversal_inr,
            SUM(e.net_revenue_inr) AS net_revenue_inr,
            SUM(e.rider_cost_inr) AS rider_cost_inr,
            SUM(e.packaging_cost_inr) AS packaging_cost_inr,
            SUM(e.allocated_store_cost_inr) AS allocated_store_cost_inr,
            SUM(e.contribution_margin_pre_store_inr) AS cm_pre_store_inr,
            SUM(e.contribution_margin_inr) AS contribution_margin_inr,
            SUM(e.contribution_margin_ex_refund_inr) AS cm_ex_refund_inr,
            SUM(e.contribution_margin_prorated_disc_inr) AS cm_prorated_disc_inr,
            SUM(e.delivered_minutes) AS sum_delivered_minutes,
            SUM(CAST(e.promised_minutes AS DOUBLE)) AS sum_promised_minutes
        FROM mart.fact_order_economics e
        GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
    """,
    # Exact delivery-time distribution for SLA charts
    "agg_delivery_time": """
        SELECT
            city,
            since_launch,
            day_night_band,
            experiment_group,
            promised_minutes,
            delivered_minutes,
            COUNT(*) AS orders
        FROM mart.fact_order_economics
        GROUP BY 1, 2, 3, 4, 5, 6
    """,
    # Customer day/night frequency cube for customer behaviour distributions
    "agg_customer_band": """
        SELECT
            customer_id,
            city,
            experiment_group,
            since_launch,
            day_night_band,
            COUNT(*) AS orders,
            SUM(CAST(gmv AS DOUBLE)) AS gmv,
            SUM(contribution_margin_inr) AS cm_inr
        FROM mart.fact_order_economics
        GROUP BY 1, 2, 3, 4, 5
    """,
    # Direct validated mart exports
    "dim_date": "SELECT * FROM mart.dim_date ORDER BY date_key",
    "dim_hour_band": "SELECT * FROM mart.dim_hour_band ORDER BY hour_ist",
    "dim_stores": "SELECT * FROM mart.dim_stores ORDER BY store_id",
    "fact_store_night_costs": "SELECT * FROM mart.fact_store_night_costs ORDER BY night_date, store_id",
    "mart_city_hour_band_economics": "SELECT * FROM mart.mart_city_hour_band_economics ORDER BY since_launch, is_night, city",
    "mart_unit_economics_by_hour_band": "SELECT * FROM mart.mart_unit_economics_by_hour_band ORDER BY since_launch, hour_band",
    "mart_weekly_city_performance": "SELECT * FROM mart.mart_weekly_city_performance ORDER BY week_num, is_night, city",
    "mart_customer_night_metrics": "SELECT * FROM mart.mart_customer_night_metrics ORDER BY customer_id",
    "business_question_answers": "SELECT * FROM mart.business_question_answers ORDER BY question_no",
    # Experiment summary exports
    "exp_summary_results": "SELECT * FROM mart.exp_summary_results",
    "exp_baseline_balance": "SELECT * FROM mart.exp_baseline_balance",
    "exp_novelty_weekly": "SELECT * FROM mart.exp_novelty_weekly ORDER BY week_num",
    # Data quality & audit exports (small summaries only)
    "audit_dq_validation_results": "SELECT * FROM audit.dq_validation_results ORDER BY domain, check_name",
    "audit_reconciliation_summary": "SELECT * FROM audit.reconciliation_summary ORDER BY sort_order",
    "audit_city_report": "SELECT * FROM audit.city_report ORDER BY raw_row_count DESC",
    "audit_timestamp_report": "SELECT * FROM audit.timestamp_report ORDER BY stage, timestamp_format, source_system",
    "audit_cross_table_city_check": "SELECT * FROM audit.cross_table_city_check",
    "audit_dup_summary": """
        SELECT
            raw_differing_fields,
            all_source_systems,
            resolution_decision,
            COUNT(*) AS dup_groups,
            SUM(raw_record_count - 1) AS extra_copies
        FROM audit.duplicate_order_resolution
        GROUP BY 1, 2, 3
        ORDER BY dup_groups DESC
    """,
    "meta_ingestion_log": "SELECT table_name, source_file, format, source_bytes, expected_rows, loaded_rows, expected_cols, loaded_cols, status FROM meta.ingestion_log ORDER BY table_name",
}


def main() -> int:
    if not DB_PATH.exists():
        print(f"ERROR: DuckDB database not found at {DB_PATH}", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    manifest = []
    total_bytes = 0
    for name, sql in EXPORTS.items():
        out_path = OUT_DIR / f"{name}.parquet"
        con.execute(
            f"COPY ({sql}) TO '{out_path.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000);"
        )
        rows = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_path.as_posix()}');").fetchone()[0]
        sz = out_path.stat().st_size
        total_bytes += sz
        manifest.append({"artifact": name, "file": out_path.name, "rows": rows, "bytes": sz, "kib": round(sz / 1024, 1)})
        print(f"  [OK] {out_path.name:40s} rows={rows:>7,}  size={sz / 1024:>7.1f} KiB")

    con.close()
    (OUT_DIR / "manifest.json").write_text(
        json.dumps({"total_bytes": total_bytes, "total_mib": round(total_bytes / (1024**2), 3), "artifacts": manifest}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\nTotal Parquet export size: {total_bytes / (1024**2):.3f} MiB ({len(manifest)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
