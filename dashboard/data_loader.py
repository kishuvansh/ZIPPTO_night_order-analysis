"""Dual-source read-only data loader for the Zippto Night Owl dashboard.

Authoritative source priority:
1. Local DuckDB warehouse (data/zippto.duckdb, read_only=True) when present
   and ZIPPTO_DATA_SOURCE is not set to 'parquet'.
2. Curated ZSTD Parquet artifacts (data/marts_parquet/*.parquet) for portable
   Streamlit Community Cloud deployment (no .duckdb committed to GitHub).

All queries return identical schemas and exact Milestone 1-4 metrics in both modes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "zippto.duckdb"
PARQUET_DIR = PROJECT_ROOT / "data" / "marts_parquet"
EXP_LOG_DIR = PROJECT_ROOT / "logs" / "experiment_reports"

DUCKDB_QUERIES: dict[str, str] = {
    "agg_order_cube": """
        SELECT
            e.week_num, e.since_launch, e.city, e.hour_band, e.hour_band_sort,
            e.order_hour_ist, e.is_night, e.day_night_band, e.experiment_group, e.store_id,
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
    "agg_delivery_time": """
        SELECT city, since_launch, day_night_band, experiment_group,
               promised_minutes, delivered_minutes, COUNT(*) AS orders
        FROM mart.fact_order_economics
        GROUP BY 1, 2, 3, 4, 5, 6
    """,
    "agg_customer_band": """
        SELECT customer_id, city, experiment_group, since_launch, day_night_band,
               COUNT(*) AS orders, SUM(CAST(gmv AS DOUBLE)) AS gmv,
               SUM(contribution_margin_inr) AS cm_inr
        FROM mart.fact_order_economics
        GROUP BY 1, 2, 3, 4, 5
    """,
    "dim_date": "SELECT * FROM mart.dim_date ORDER BY date_key",
    "dim_hour_band": "SELECT * FROM mart.dim_hour_band ORDER BY hour_ist",
    "dim_stores": "SELECT * FROM mart.dim_stores ORDER BY store_id",
    "fact_store_night_costs": "SELECT * FROM mart.fact_store_night_costs ORDER BY night_date, store_id",
    "mart_city_hour_band_economics": "SELECT * FROM mart.mart_city_hour_band_economics ORDER BY since_launch, is_night, city",
    "mart_unit_economics_by_hour_band": "SELECT * FROM mart.mart_unit_economics_by_hour_band ORDER BY since_launch, hour_band",
    "mart_weekly_city_performance": "SELECT * FROM mart.mart_weekly_city_performance ORDER BY week_num, is_night, city",
    "mart_customer_night_metrics": "SELECT * FROM mart.mart_customer_night_metrics ORDER BY customer_id",
    "business_question_answers": "SELECT * FROM mart.business_question_answers ORDER BY question_no",
    "exp_summary_results": "SELECT * FROM mart.exp_summary_results",
    "exp_baseline_balance": "SELECT * FROM mart.exp_baseline_balance",
    "exp_novelty_weekly": "SELECT * FROM mart.exp_novelty_weekly ORDER BY week_num",
    "audit_dq_validation_results": "SELECT * FROM audit.dq_validation_results ORDER BY domain, check_name",
    "audit_reconciliation_summary": "SELECT * FROM audit.reconciliation_summary ORDER BY sort_order",
    "audit_city_report": "SELECT * FROM audit.city_report ORDER BY raw_row_count DESC",
    "audit_timestamp_report": "SELECT * FROM audit.timestamp_report ORDER BY stage, timestamp_format, source_system",
    "audit_cross_table_city_check": "SELECT * FROM audit.cross_table_city_check",
    "audit_dup_summary": """
        SELECT raw_differing_fields, all_source_systems, resolution_decision,
               COUNT(*) AS dup_groups, SUM(raw_record_count - 1) AS extra_copies
        FROM audit.duplicate_order_resolution
        GROUP BY 1, 2, 3
        ORDER BY dup_groups DESC
    """,
    "meta_ingestion_log": "SELECT table_name, source_file, format, source_bytes, expected_rows, loaded_rows, expected_cols, loaded_cols, status FROM meta.ingestion_log ORDER BY table_name",
}


def resolve_data_source() -> str:
    """Choose 'duckdb' locally (unless forced to 'parquet') or 'parquet' on cloud."""
    forced = os.getenv("ZIPPTO_DATA_SOURCE", "").strip().lower()
    if forced == "parquet":
        return "parquet"
    if forced == "duckdb" and DB_PATH.exists():
        return "duckdb"
    if DB_PATH.exists():
        return "duckdb"
    return "parquet"


def _normalize_numeric_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    """Convert Decimal/object numeric columns consistently across DuckDB & Parquet."""
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == "object":
            sample = out[col].dropna()
            if len(sample) > 0 and type(sample.iloc[0]).__name__ == "Decimal":
                out[col] = out[col].astype(float)
    return out


def _load_bundle_uncached(source: str) -> dict[str, pd.DataFrame]:
    data: dict[str, pd.DataFrame] = {}
    if source == "duckdb":
        con = duckdb.connect(str(DB_PATH), read_only=True)
        try:
            for key, sql in DUCKDB_QUERIES.items():
                data[key] = _normalize_numeric_dtypes(con.execute(sql).fetchdf())
        finally:
            con.close()
    else:
        for key in DUCKDB_QUERIES:
            pq_path = PARQUET_DIR / f"{key}.parquet"
            if not pq_path.exists():
                raise FileNotFoundError(f"Missing deployment Parquet artifact: {pq_path}")
            data[key] = _normalize_numeric_dtypes(pd.read_parquet(pq_path))
    return data


@st.cache_data(show_spinner="Loading analytical warehouse...", ttl=3600)
def load_all_tables(source: str) -> dict[str, pd.DataFrame]:
    return _load_bundle_uncached(source)


@st.cache_data(show_spinner=False, ttl=3600)
def load_experiment_json() -> dict:
    summary_path = EXP_LOG_DIR / "experiment_summary.json"
    if summary_path.exists():
        return json.loads(summary_path.read_text(encoding="utf-8"))
    return {}


@st.cache_data(show_spinner=False, ttl=3600)
def load_city_q12_heterogeneity() -> pd.DataFrame:
    p = EXP_LOG_DIR / "city_q12_heterogeneity.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


@st.cache_data(show_spinner=False, ttl=3600)
def load_group_totals() -> pd.DataFrame:
    p = EXP_LOG_DIR / "group_totals.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


@st.cache_data(show_spinner=False, ttl=3600)
def load_novelty_interaction_tests() -> list[dict]:
    p = EXP_LOG_DIR / "novelty_interaction_tests.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


@st.cache_data(show_spinner=False, ttl=3600)
def load_parquet_manifest() -> dict:
    p = PARQUET_DIR / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
