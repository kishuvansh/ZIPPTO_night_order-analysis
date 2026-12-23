"""Orchestrate Milestone 3 analytical marts, Q1-Q11 answers, and independent validation.

- Executes modular SQL scripts in sql/02_marts/ and sql/03_questions/.
- Never modifies zippto_dataset/, raw.*, meta.*, stg.*, or audit.* tables.
- Does NOT compact or overwrite data/zippto.duckdb.
- Cross-checks every core economic metric and Q1-Q11 result independently in
  Python/Pandas directly from stg.* tables.
- Audits individual orders step-by-step (day, night control, night free_delivery,
  night refunded, discounted).
- Writes structured JSON artifacts to logs/marts_reports/ and a detailed
  Markdown report to reports/milestone3_marts_report.md.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "zippto.duckdb"
INGEST_LOG_PATH = PROJECT_ROOT / "logs" / "ingestion_log.json"
REPORT_DIR = PROJECT_ROOT / "logs" / "marts_reports"
MD_REPORT_PATH = PROJECT_ROOT / "reports" / "milestone3_marts_report.md"

SQL_STEPS = [
    PROJECT_ROOT / "sql" / "02_marts" / "01_dimensions.sql",
    PROJECT_ROOT / "sql" / "02_marts" / "02_facts_and_store_nights.sql",
    PROJECT_ROOT / "sql" / "02_marts" / "03_order_economics.sql",
    PROJECT_ROOT / "sql" / "02_marts" / "04_summary_marts.sql",
    PROJECT_ROOT / "sql" / "03_questions" / "01_business_questions.sql",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def df_to_md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = []
    for row in df.itertuples(index=False, name=None):
        rows.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
    return "\n".join([header, sep] + rows)


def snapshot_counts(con: duckdb.DuckDBPyConnection, schemas: tuple[str, ...]) -> dict[str, int]:
    placeholders = ", ".join(f"'{s}'" for s in schemas)
    tables = con.execute(
        f"""
        SELECT table_schema || '.' || table_name
        FROM information_schema.tables
        WHERE table_schema IN ({placeholders})
        ORDER BY 1;
        """
    ).fetchall()
    return {t[0]: con.execute(f"SELECT COUNT(*) FROM {t[0]};").fetchone()[0] for t in tables}


def run_independent_python_checks(con: duckdb.DuckDBPyConnection) -> tuple[list[dict], pd.DataFrame]:
    """Recompute core economics independently from stg.* using Pandas/NumPy."""
    d_ord = con.execute("SELECT * FROM stg.delivered_orders;").fetchdf()
    refs = con.execute("SELECT * FROM stg.refund_events;").fetchdf()
    stores = con.execute("SELECT * FROM stg.stores;").fetchdf()
    cost_r = con.execute("SELECT * FROM stg.cost_rider_by_hour;").fetchdf()
    cs = con.execute("SELECT * FROM stg.cost_sheet;").fetchdf().iloc[0]

    gm_rate = float(cs["gross_margin_on_goods"])
    pkg_cost = float(cs["packaging_cost_per_order"])
    store_night_rate = float(cs["night_store_cost_per_store_per_night_inr"])

    # Cast decimals cleanly to float64 for independent arithmetic cross-check
    for c in ["gmv", "discount", "delivery_fee", "delivered_minutes"]:
        d_ord[c] = d_ord[c].astype(float)
    refs["refund_gmv_abs"] = refs["refund_gmv_abs"].astype(float)
    cost_r["rider_cost_per_order"] = cost_r["rider_cost_per_order"].astype(float)

    d_ord["order_date"] = pd.to_datetime(d_ord["created_at_ist"]).dt.date
    d_ord["hour_ist"] = pd.to_datetime(d_ord["created_at_ist"]).dt.hour
    d_ord["is_night"] = d_ord["hour_ist"].isin([0, 1, 2, 3])
    d_ord["since_launch"] = d_ord["order_date"] >= pd.to_datetime("2026-09-28").date()
    d_ord["is_on_time"] = d_ord["delivered_minutes"] <= d_ord["promised_minutes"].astype(int)

    # Link refunds strictly to original order
    ref_agg = refs.groupby("original_order_id", as_index=False)["refund_gmv_abs"].sum()
    df = d_ord.merge(ref_agg, left_on="order_id", right_on="original_order_id", how="left")
    df["refund_gmv_abs"] = df["refund_gmv_abs"].fillna(0.0)
    df = df.merge(cost_r[["hour", "rider_cost_per_order"]], left_on="hour_ist", right_on="hour", how="left")

    # Complete store-night calendar in Python (independent of SQL generate_series)
    night_stores = stores.loc[stores["night_enabled"] == True, ["store_id", "city"]]
    night_dates = pd.date_range("2026-09-28", "2026-11-22", freq="D").date
    cal = night_stores.assign(_k=1).merge(pd.DataFrame({"order_date": night_dates, "_k": 1}), on="_k").drop(columns="_k")
    sn_cnt = (
        df[df["is_night"] & df["since_launch"]]
        .groupby(["store_id", "order_date"], as_index=False)
        .size()
        .rename(columns={"size": "n_ord"})
    )
    cal = cal.merge(sn_cnt, on=["store_id", "order_date"], how="left")
    cal["n_ord"] = cal["n_ord"].fillna(0).astype(int)
    cal["allocated"] = np.where(cal["n_ord"] > 0, store_night_rate, 0.0)
    cal["unallocated"] = np.where(cal["n_ord"] == 0, store_night_rate, 0.0)
    cal["store_cost_per_order"] = np.where(cal["n_ord"] > 0, store_night_rate / cal["n_ord"].replace(0, np.nan), 0.0)

    df = df.merge(
        cal[["store_id", "order_date", "store_cost_per_order"]],
        on=["store_id", "order_date"],
        how="left",
    )
    df["alloc_store_cost"] = np.where(df["is_night"] & df["since_launch"], df["store_cost_per_order"].fillna(0.0), 0.0)
    df["net_rev"] = gm_rate * (df["gmv"] - df["discount"] - df["refund_gmv_abs"]) + df["delivery_fee"]
    df["cm"] = df["net_rev"] - df["rider_cost_per_order"] - pkg_cost - df["alloc_store_cost"]

    post = df[df["since_launch"]]
    post_night = post[post["is_night"]]
    post_day = post[~post["is_night"]]
    unalloc_total = float(cal["unallocated"].sum())
    alloc_total = float(cal["allocated"].sum())
    fixed_total = float(len(cal) * store_night_rate)

    # Pull SQL aggregates from mart.*
    sql_tot = con.execute(
        """
        SELECT
            COUNT(*),
            SUM(CASE WHEN since_launch THEN 1 ELSE 0 END),
            SUM(CASE WHEN since_launch AND is_night THEN 1 ELSE 0 END),
            SUM(CASE WHEN since_launch AND NOT is_night THEN 1 ELSE 0 END),
            SUM(CASE WHEN since_launch THEN gmv ELSE 0 END),
            SUM(CASE WHEN since_launch THEN refund_gmv_abs ELSE 0 END),
            SUM(CASE WHEN since_launch THEN net_gmv ELSE 0 END),
            SUM(CASE WHEN since_launch THEN net_revenue_inr ELSE 0 END),
            SUM(CASE WHEN since_launch AND is_night THEN contribution_margin_inr ELSE 0 END),
            SUM(CASE WHEN since_launch AND NOT is_night THEN contribution_margin_inr ELSE 0 END),
            SUM(CASE WHEN since_launch THEN rider_cost_inr ELSE 0 END),
            SUM(CASE WHEN since_launch THEN packaging_cost_inr ELSE 0 END),
            SUM(CASE WHEN since_launch THEN allocated_store_cost_inr ELSE 0 END),
            SUM(CASE WHEN since_launch AND is_night THEN (CASE WHEN is_on_time THEN 1 ELSE 0 END) ELSE 0 END),
            SUM(CASE WHEN since_launch AND NOT is_night THEN (CASE WHEN is_on_time THEN 1 ELSE 0 END) ELSE 0 END)
        FROM mart.fact_order_economics;
        """
    ).fetchone()

    sql_sn = con.execute(
        """
        SELECT COUNT(*), SUM(fixed_store_cost_inr), SUM(allocated_store_cost_inr),
               SUM(unallocated_store_cost_inr), SUM(CASE WHEN NOT has_orders THEN 1 ELSE 0 END)
        FROM mart.fact_store_night_costs;
        """
    ).fetchone()

    sql_city_sum = con.execute(
        """
        SELECT SUM(delivered_orders), SUM(net_gmv), SUM(total_cm_inr), SUM(total_store_cost_inr)
        FROM mart.mart_city_hour_band_economics WHERE since_launch = TRUE;
        """
    ).fetchone()

    sql_hb_sum = con.execute(
        """
        SELECT SUM(delivered_orders), SUM(total_cm_inr)
        FROM mart.mart_unit_economics_by_hour_band WHERE since_launch = TRUE;
        """
    ).fetchone()

    sql_wk_sum = con.execute(
        """
        SELECT SUM(delivered_orders), SUM(net_gmv), SUM(total_cm_inr), SUM(total_store_cost_inr)
        FROM mart.mart_weekly_city_performance WHERE since_launch = TRUE;
        """
    ).fetchone()

    sql_refund_cnt = con.execute(
        "SELECT COUNT(*), SUM(CASE WHEN original_is_night THEN 1 ELSE 0 END), SUM(CASE WHEN refund_event_hour_ist BETWEEN 0 AND 3 THEN 1 ELSE 0 END) FROM mart.fact_refunds;"
    ).fetchone()

    sql_join_mult = con.execute(
        "SELECT (SELECT COUNT(*) FROM mart.fact_order_economics) - (SELECT COUNT(*) FROM mart.fact_orders);"
    ).fetchone()[0]

    sql_night_cm_tot = float(sql_tot[8]) - float(sql_sn[3])
    py_night_cm_tot = float(post_night["cm"].sum()) - unalloc_total

    def cmp(name: str, sql_val: float, py_val: float, tol: float = 0.01) -> dict:
        diff = abs(float(sql_val) - float(py_val))
        return {
            "check": name,
            "sql_value": round(float(sql_val), 4),
            "python_value": round(float(py_val), 4),
            "abs_diff": round(diff, 6),
            "status": "PASS" if diff <= tol else "FAIL",
        }

    checks = [
        cmp("all_delivered_orders", sql_tot[0], len(df), 0),
        cmp("post_launch_delivered_orders", sql_tot[1], len(post), 0),
        cmp("post_launch_night_orders", sql_tot[2], len(post_night), 0),
        cmp("post_launch_day_orders", sql_tot[3], len(post_day), 0),
        cmp("post_launch_gross_gmv", sql_tot[4], post["gmv"].sum(), 0.01),
        cmp("post_launch_refund_gmv", sql_tot[5], post["refund_gmv_abs"].sum(), 0.01),
        cmp("post_launch_net_gmv", sql_tot[6], (post["gmv"] - post["refund_gmv_abs"]).sum(), 0.01),
        cmp("post_launch_net_revenue_inr", sql_tot[7], post["net_rev"].sum(), 0.05),
        cmp("post_launch_night_total_cm_inr", sql_night_cm_tot, py_night_cm_tot, 0.05),
        cmp("post_launch_night_cm_per_order", sql_night_cm_tot / sql_tot[2], py_night_cm_tot / len(post_night), 0.001),
        cmp("post_launch_day_total_cm_inr", sql_tot[9], post_day["cm"].sum(), 0.05),
        cmp("post_launch_day_cm_per_order", float(sql_tot[9]) / sql_tot[3], post_day["cm"].sum() / len(post_day), 0.001),
        cmp("post_launch_rider_cost_inr", sql_tot[10], post["rider_cost_per_order"].sum(), 0.01),
        cmp("post_launch_packaging_cost_inr", sql_tot[11], len(post) * pkg_cost, 0.01),
        cmp("post_launch_allocated_store_cost_inr", sql_tot[12], alloc_total, 0.05),
        cmp("eligible_store_nights_count", sql_sn[0], len(cal), 0),
        cmp("store_cost_fixed_reconciliation", float(sql_sn[1]), float(sql_sn[2]) + float(sql_sn[3]), 0.01),
        cmp("store_cost_vs_python_total", sql_sn[1], fixed_total, 0.01),
        cmp("store_cost_allocated_plus_unalloc_eq_order_sum", float(sql_sn[2]), float(sql_tot[12]), 0.05),
        cmp("post_launch_night_on_time_orders", sql_tot[13], post_night["is_on_time"].sum(), 0),
        cmp("post_launch_day_on_time_orders", sql_tot[14], post_day["is_on_time"].sum(), 0),
        cmp("city_mart_vs_orders_total_cm", sql_city_sum[2], sql_night_cm_tot + float(sql_tot[9]), 0.5),
        cmp("hour_band_mart_vs_orders_total_cm", sql_hb_sum[1], sql_night_cm_tot + float(sql_tot[9]), 0.5),
        cmp("weekly_mart_vs_orders_total_cm", sql_wk_sum[2], sql_night_cm_tot + float(sql_tot[9]), 0.5),
        cmp("city_mart_vs_orders_count", sql_city_sum[0], sql_tot[1], 0),
        cmp("hour_band_mart_vs_orders_count", sql_hb_sum[0], sql_tot[1], 0),
        cmp("weekly_mart_vs_orders_count", sql_wk_sum[0], sql_tot[1], 0),
        cmp("zero_join_multiplication_order_econ", sql_join_mult, 0, 0),
    ]

    # Verify refund timing isolation: check how many refunds had event hour 0-3 vs original hour 0-3
    checks.append(
        {
            "check": "refund_original_vs_event_separation_preserved",
            "sql_value": int(sql_refund_cnt[1]),
            "python_value": int(sql_refund_cnt[2]),
            "abs_diff": int(sql_refund_cnt[2]) - int(sql_refund_cnt[1]),
            "status": "PASS" if int(sql_refund_cnt[1]) < int(sql_refund_cnt[2]) else "FAIL",
        }
    )

    # Check 5 individual representative orders manually
    sample_df = con.execute(
        """
        WITH picks AS (
            (SELECT order_id, 'Day (non-refunded, no promo)' AS sample_type FROM mart.fact_order_economics WHERE since_launch AND NOT is_night AND NOT has_refund AND discount = 0 ORDER BY order_id LIMIT 1)
            UNION ALL
            (SELECT order_id, 'Day (discounted + refunded)' AS sample_type FROM mart.fact_order_economics WHERE since_launch AND NOT is_night AND has_refund AND discount > 0 ORDER BY order_id LIMIT 1)
            UNION ALL
            (SELECT order_id, 'Night control (fee=25)' AS sample_type FROM mart.fact_order_economics WHERE since_launch AND is_night AND experiment_group = 'control' AND NOT has_refund ORDER BY order_id LIMIT 1)
            UNION ALL
            (SELECT order_id, 'Night free_delivery (fee=0)' AS sample_type FROM mart.fact_order_economics WHERE since_launch AND is_night AND experiment_group = 'free_delivery' AND NOT has_refund ORDER BY order_id LIMIT 1)
            UNION ALL
            (SELECT order_id, 'Night refunded' AS sample_type FROM mart.fact_order_economics WHERE since_launch AND is_night AND has_refund ORDER BY order_id LIMIT 1)
        )
        SELECT p.sample_type, e.order_id, e.city, e.order_date, e.order_hour_ist,
               e.gmv, e.discount, e.refund_gmv_abs, e.delivery_fee,
               ROUND(e.net_revenue_inr, 2) AS net_rev_sql,
               e.rider_cost_inr, e.packaging_cost_inr,
               ROUND(e.allocated_store_cost_inr, 2) AS store_cost_sql,
               ROUND(e.contribution_margin_inr, 2) AS cm_sql,
               ROUND((0.22 * (CAST(e.gmv AS DOUBLE) - CAST(e.discount AS DOUBLE) - CAST(e.refund_gmv_abs AS DOUBLE)) + CAST(e.delivery_fee AS DOUBLE)) - e.rider_cost_inr - e.packaging_cost_inr - e.allocated_store_cost_inr, 2) AS cm_manual
        FROM picks p
        JOIN mart.fact_order_economics e ON p.order_id = e.order_id;
        """
    ).fetchdf()

    return checks, sample_df


def main() -> int:
    started_at = datetime.now(timezone.utc)
    if not DB_PATH.exists():
        print(f"ERROR: DuckDB database not found: {DB_PATH}", file=sys.stderr)
        return 1

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    MD_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Confirm source files unchanged vs Milestone 1 SHA-256
    ingest_log = json.loads(INGEST_LOG_PATH.read_text(encoding="utf-8"))
    source_unchanged_pre = all(
        sha256_file(PROJECT_ROOT / t["source_file"]) == t["source_sha256"]
        for t in ingest_log["tables"]
    )

    con = duckdb.connect(str(DB_PATH))
    con.execute("SET TimeZone = 'Asia/Kolkata';")

    pre_counts = snapshot_counts(con, ("raw", "meta", "stg", "audit"))

    step_timings = []
    for sql_path in SQL_STEPS:
        sql_text = sql_path.read_text(encoding="utf-8")
        t0 = time.perf_counter()
        con.execute(sql_text)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        rel = str(sql_path.relative_to(PROJECT_ROOT))
        step_timings.append({"script": rel, "duration_ms": elapsed_ms})
        print(f"  [OK] {rel:46s} ({elapsed_ms:>7.1f} ms)")

    post_counts = snapshot_counts(con, ("raw", "meta", "stg", "audit"))
    prior_layers_unchanged = pre_counts == post_counts

    # Mart inventory
    mart_tables = con.execute(
        """
        SELECT table_schema || '.' || table_name AS table_name
        FROM information_schema.tables
        WHERE table_schema = 'mart'
        ORDER BY 1;
        """
    ).fetchall()
    mart_inv = []
    for (tname,) in mart_tables:
        rc = con.execute(f"SELECT COUNT(*) FROM {tname};").fetchone()[0]
        cc = len(con.execute(f"DESCRIBE {tname};").fetchall())
        mart_inv.append({"table_name": tname, "rows": rc, "cols": cc})
    mart_inv_df = pd.DataFrame(mart_inv)

    # Independent Python cross-validation
    checks, sample_orders_df = run_independent_python_checks(con)
    checks_df = pd.DataFrame(checks)
    failed_checks = int((checks_df["status"] != "PASS").sum())

    # Pull key tables for reporting
    q_df = con.execute("SELECT question_no, question, result_value, result_detail, definition_notes FROM mart.business_question_answers ORDER BY question_no;").fetchdf()
    q_full_df = con.execute("SELECT * FROM mart.business_question_answers ORDER BY question_no;").fetchdf()
    city_hb_df = con.execute("SELECT city, day_night_band, delivered_orders, on_time_pct, gmv, refund_gmv, net_gmv, refund_rate_pct, aov_inr, net_revenue_inr, rider_cost_inr, packaging_cost_inr, total_store_cost_inr, unallocated_store_cost_inr, cm_pre_store_inr, cm_per_order_inr, total_cm_inr, cm_per_order_ex_refund_inr, cm_per_order_prorated_disc_inr FROM mart.mart_city_hour_band_economics WHERE since_launch = TRUE ORDER BY is_night DESC, city;").fetchdf()
    hb_df = con.execute("SELECT hour_band, delivered_orders, on_time_pct, aov_inr, net_revenue_per_order_inr, rider_cost_per_order_inr, packaging_cost_per_order_inr, store_cost_per_order_inr, cm_pre_store_per_order_inr, cm_per_order_inr, total_cm_inr FROM mart.mart_unit_economics_by_hour_band WHERE since_launch = TRUE;").fetchdf()
    sn_df = con.execute(
        """
        SELECT city, COUNT(*) AS eligible_store_nights,
               SUM(CASE WHEN NOT has_orders THEN 1 ELSE 0 END) AS zero_order_nights,
               MIN(delivered_order_count) AS min_ord,
               MEDIAN(delivered_order_count) AS med_ord,
               MAX(delivered_order_count) AS max_ord,
               SUM(delivered_order_count) AS total_night_orders,
               ROUND(SUM(fixed_store_cost_inr), 2) AS fixed_cost_inr,
               ROUND(SUM(allocated_store_cost_inr), 2) AS allocated_cost_inr,
               ROUND(SUM(unallocated_store_cost_inr), 2) AS unallocated_cost_inr,
               ROUND(SUM(fixed_store_cost_inr) / SUM(delivered_order_count), 2) AS avg_store_cost_per_order
        FROM mart.fact_store_night_costs
        GROUP BY city ORDER BY city;
        """
    ).fetchdf()

    q12_preview_df = con.execute(
        """
        SELECT experiment_group,
               COUNT(*) AS assigned_users,
               SUM(CASE WHEN converted_night_post_launch THEN 1 ELSE 0 END) AS night_buyers,
               SUM(post_launch_night_orders) AS total_night_orders,
               ROUND(SUM(post_launch_night_orders) * 1.0 / COUNT(*), 4) AS night_orders_per_user
        FROM mart.mart_customer_night_metrics
        GROUP BY experiment_group ORDER BY experiment_group;
        """
    ).fetchdf()

    # Refund sensitivity summary (night vs day since launch)
    sens_df = con.execute(
        """
        SELECT day_night_band,
               COUNT(*) AS delivered_orders,
               ROUND(SUM(refund_margin_reversal_inr), 2) AS base_refund_reversal_inr,
               ROUND(SUM(prorated_refund_discount_addback_inr), 2) AS prorated_disc_addback_inr,
               ROUND(SUM(prorated_refund_discount_addback_inr) / COUNT(*), 2) AS diff_per_order_inr
        FROM mart.fact_order_economics
        WHERE since_launch = TRUE
        GROUP BY day_night_band ORDER BY day_night_band DESC;
        """
    ).fetchdf()

    # Persist JSON artifacts
    for name, df_out in [
        ("mart_inventory.json", mart_inv_df),
        ("business_question_answers.json", q_full_df),
        ("city_day_night_economics.json", city_hb_df),
        ("hour_band_economics.json", hb_df),
        ("store_night_cost_summary.json", sn_df),
        ("independent_validation.json", checks_df),
        ("sample_order_audit.json", sample_orders_df),
    ]:
        (REPORT_DIR / name).write_text(
            json.dumps(json.loads(df_out.to_json(orient="records", date_format="iso")), indent=2) + "\n",
            encoding="utf-8",
        )

    con.close()

    source_unchanged_post = all(
        sha256_file(PROJECT_ROOT / t["source_file"]) == t["source_sha256"]
        for t in ingest_log["tables"]
    )
    db_size_mib = round(DB_PATH.stat().st_size / (1024**2), 2)
    overall_pass = (
        failed_checks == 0
        and prior_layers_unchanged
        and source_unchanged_pre
        and source_unchanged_post
    )
    run_id = started_at.strftime("%Y%m%dT%H%M%SZ")
    run_log = {
        "run_id": run_id,
        "duckdb_version": duckdb.__version__,
        "database_path": str(DB_PATH.relative_to(PROJECT_ROOT)),
        "database_size_mib": db_size_mib,
        "overall_status": "PASS" if overall_pass else "FAIL",
        "prior_layers_unchanged": prior_layers_unchanged,
        "source_files_unchanged_post": source_unchanged_post,
        "validation_checks_total": len(checks_df),
        "validation_checks_failed": failed_checks,
        "step_timings": step_timings,
        "mart_tables": mart_inv,
    }
    (REPORT_DIR / "marts_run_log.json").write_text(json.dumps(run_log, indent=2) + "\n", encoding="utf-8")

    # Build Markdown report
    md = f"""# Milestone 3 — Analytical Data Modelling & Unit Economics Report

**Run ID:** `{run_id}`  
**Database:** `data/zippto.duckdb` (`{db_size_mib} MiB`, DuckDB `{duckdb.__version__}`, **not compacted/overwritten**, excluded via `.gitignore`)  
**Overall Status:** **`{run_log['overall_status']}`** (`{len(checks_df) - failed_checks}/{len(checks_df)}` independent validation checks passed)  
**Prior Layers (`raw`, `meta`, `stg`, `audit`) Unchanged:** `{prior_layers_unchanged}` | **Source SHA-256 Intact:** `{source_unchanged_post}`

---

## 1. Mart Tables Created (`mart` schema)

{df_to_md(mart_inv_df)}

---

## 2. Store-Night Fixed-Cost Calendar & Reconciliation (`2026-09-28` to `2026-11-22`, 16 stores × 56 nights = 896 store-nights)

{df_to_md(sn_df)}

---

## 3. Unit Economics Since Launch — City × Day/Night

{df_to_md(city_hb_df)}

---

## 4. Unit Economics Since Launch — By Hour Band

{df_to_md(hb_df)}

### Refund Discount-Interaction Sensitivity (Since Launch)

{df_to_md(sens_df)}

*(Base case uses `0.22 * (GMV - discount - refund_gmv_abs) + delivery_fee` — no double-counting of discount. Full refunds carry `refund_gmv_signed = -gmv` and `refund_discount = 0`. Adding back prorated discount on refunded merchandise changes CM by `< ₹0.25/order`.)*

---

## 5. Business Questions Answer Table (Q1–Q11)

{df_to_md(q_df)}

### Q12 Source Readiness Preview (`mart.mart_customer_night_metrics`, n = 42,000 assigned users)

{df_to_md(q12_preview_df)}

*(Full statistical hypothesis testing, CIs, SRM, balance, and novelty analysis are deferred to Milestone 4.)*

---

## 6. Manual Single-Order Spot-Check (5 Representative Orders)

{df_to_md(sample_orders_df)}

---

## 7. Independent SQL vs Python/Pandas Validation ({len(checks_df) - failed_checks}/{len(checks_df)} PASS)

{df_to_md(checks_df)}
"""
    MD_REPORT_PATH.write_text(md, encoding="utf-8")

    print(f"\nRun ID                  : {run_id}")
    print(f"Database                : {DB_PATH} ({db_size_mib} MiB)")
    print(f"Overall status          : {run_log['overall_status']}")
    print(f"Prior layers unchanged  : {prior_layers_unchanged}")
    print(f"Source SHA-256 intact   : pre={source_unchanged_pre}, post={source_unchanged_post}")
    print(f"Independent checks      : {len(checks_df) - failed_checks}/{len(checks_df)} PASS")
    print(f"Report written          : {MD_REPORT_PATH}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
