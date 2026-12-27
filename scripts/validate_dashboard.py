"""Validate DuckDB vs Parquet parity, KPI accuracy, and portable paths for Milestone 5."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.data_loader import _load_bundle_uncached

OUT_JSON = PROJECT_ROOT / "logs" / "dashboard_validation.json"


def main() -> int:
    print("Loading data via DuckDB and Parquet...")
    d_db = _load_bundle_uncached("duckdb")
    d_pq = _load_bundle_uncached("parquet")

    checks = []

    def add_check(name: str, actual, expected, tol: float | None = None):
        if tol is not None:
            ok = abs(float(actual) - float(expected)) <= tol
            diff = round(float(actual) - float(expected), 6)
        else:
            ok = actual == expected
            diff = 0 if ok else "MISMATCH"
        checks.append({"check": name, "actual": actual, "expected": expected, "diff": diff, "status": "PASS" if ok else "FAIL"})

    # 1. Table & row-count parity across all 22 artifacts
    add_check("all_22_tables_match_keys", sorted(d_db.keys()) == sorted(d_pq.keys()), True)
    for k in sorted(d_db.keys()):
        add_check(f"row_count_parity:{k}", len(d_pq[k]), len(d_db[k]))

    # 2. Exact additive cube numeric parity (DuckDB vs Parquet)
    for col in ["delivered_orders", "on_time_orders", "gmv", "discount", "refund_gmv", "net_gmv", "net_revenue_inr", "rider_cost_inr", "packaging_cost_inr", "allocated_store_cost_inr", "contribution_margin_inr"]:
        add_check(f"cube_sum_parity:{col}", round(float(d_pq["agg_order_cube"][col].sum()), 4), round(float(d_db["agg_order_cube"][col].sum()), 4), tol=0.05)

    # 3. Cross-check dashboard KPI formulas against Milestone 3 & 4 validated outputs
    cube = d_pq["agg_order_cube"]
    post = cube[cube["since_launch"] == True]
    post_n = post[post["is_night"] == True]
    post_d = post[post["is_night"] == False]
    unalloc = float(d_pq["fact_store_night_costs"]["unallocated_store_cost_inr"].sum())

    add_check("kpi_q1_delivered_orders_16w", int(cube["delivered_orders"].sum()), 316981)
    add_check("kpi_q2_post_net_gmv", round(float(post["net_gmv"].sum()), 2), 95121024.41, tol=0.05)
    add_check("kpi_q3_night_share_pct", round(100.0 * post_n["delivered_orders"].sum() / post["delivered_orders"].sum(), 2), 16.89, tol=0.01)
    add_check("kpi_q4_night_aov", round(float(post_n["gmv"].sum() / post_n["delivered_orders"].sum()), 2), 475.08, tol=0.01)
    add_check("kpi_q4_day_aov", round(float(post_d["gmv"].sum() / post_d["delivered_orders"].sum()), 2), 575.30, tol=0.01)
    add_check("kpi_q5_night_on_time_pct", round(100.0 * post_n["on_time_orders"].sum() / post_n["delivered_orders"].sum(), 2), 80.31, tol=0.01)
    add_check("kpi_q5_day_on_time_pct", round(100.0 * post_d["on_time_orders"].sum() / post_d["delivered_orders"].sum(), 2), 66.58, tol=0.01)
    add_check("kpi_q6_night_cm_per_ord", round((float(post_n["contribution_margin_inr"].sum()) - unalloc) / float(post_n["delivered_orders"].sum()), 2), -24.36, tol=0.01)
    add_check("kpi_q6_day_cm_per_ord", round(float(post_d["contribution_margin_inr"].sum()) / float(post_d["delivered_orders"].sum()), 2), 94.88, tol=0.01)

    cm_t = d_pq["mart_customer_night_metrics"]
    nb = (cm_t["post_launch_night_orders"] >= 1).sum()
    nr = (cm_t["post_launch_night_orders"] >= 2).sum()
    add_check("kpi_q8_night_repeat_pct", round(100.0 * nr / nb, 2), 85.72, tol=0.01)
    add_check("kpi_q9_night_refund_pct", round(100.0 * post_n["refund_gmv"].sum() / post_n["gmv"].sum(), 2), 2.72, tol=0.01)
    add_check("kpi_q9_day_refund_pct", round(100.0 * post_d["refund_gmv"].sum() / post_d["gmv"].sum(), 2), 1.81, tol=0.01)
    add_check("kpi_store_night_fixed_cost_total", round(float(d_pq["fact_store_night_costs"]["fixed_store_cost_inr"].sum()), 2), 2060800.00, tol=0.01)

    # Experiment Q12 parity
    exp_r = d_pq["exp_summary_results"].set_index("metric")
    add_check("kpi_q12_rel_lift_pct", round(float(exp_r.loc["night_orders_per_customer", "rel_lift_pct"]), 2), 14.85, tol=0.01)
    add_check("kpi_q12_ctrl_ord_per_user", round(float(exp_r.loc["night_orders_per_customer", "control_value"]), 4), 0.6501, tol=0.0001)
    add_check("kpi_q12_treat_ord_per_user", round(float(exp_r.loc["night_orders_per_customer", "treat_value"]), 4), 0.7467, tol=0.0001)

    # Novelty W9 & W16 parity
    nov = d_pq["exp_novelty_weekly"]
    add_check("kpi_nov_w9_lift_pct", round(float(nov.loc[nov["week_num"] == 9, "ord_rel_lift_pct"].iloc[0]), 2), 36.57, tol=0.01)
    add_check("kpi_nov_w16_lift_pct", round(float(nov.loc[nov["week_num"] == 16, "ord_rel_lift_pct"].iloc[0]), 2), -0.03, tol=0.01)

    # 4. Check NO hardcoded absolute user paths in dashboard/
    bad_paths = []
    for py_file in (PROJECT_ROOT / "dashboard").rglob("*.py"):
        txt = py_file.read_text(encoding="utf-8")
        if "/Users/" in txt or "C:\\" in txt:
            bad_paths.append(str(py_file.relative_to(PROJECT_ROOT)))
    add_check("no_hardcoded_local_paths_in_dashboard", len(bad_paths), 0)

    # 5. Parquet total bundle size check (< 10 MiB)
    pq_total_mib = sum(p.stat().st_size for p in (PROJECT_ROOT / "data" / "marts_parquet").glob("*.parquet")) / (1024**2)
    add_check("parquet_bundle_under_10_mib", pq_total_mib < 10.0, True)

    failed = [c for c in checks if c["status"] != "PASS"]
    OUT_JSON.write_text(
        json.dumps({"total_checks": len(checks), "passed": len(checks) - len(failed), "failed": len(failed), "parquet_bundle_mib": round(pq_total_mib, 3), "checks": checks}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Parity & KPI Validation: {len(checks) - len(failed)}/{len(checks)} PASS | Parquet size: {pq_total_mib:.3f} MiB")
    if failed:
        for f in failed:
            print("  FAIL:", f)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
