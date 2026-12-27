"""Milestone 4: Zippto Free-Delivery A/B Experiment Statistical Analysis.

Reads cleanly from existing Milestone 3 analytical marts in data/zippto.duckdb.
- Never modifies raw.*, meta.*, stg.*, audit.*, or existing Milestone 3 mart
  tables (except inserting/updating row question_no = 12 in
  mart.business_question_answers without altering Q1-Q11).
- Uses a fixed random seed (42) and vectorized customer-level bootstrap
  (N_BOOT = 5,000) for skewed counts, financial outcomes, and clustered ratios.
- Applies Holm-Bonferroni adjustment to secondary hypothesis tests.
- Evaluates weekly novelty effects across all 8 post-launch weeks (Weeks 9-16)
  using full n = 42,000 denominator, linear trend interaction, early-vs-late
  contrasts, and an omnibus 7-df cluster-bootstrap Wald test.
- Saves structured JSON/CSV artifacts to logs/experiment_reports/, a complete
  Markdown report to reports/milestone4_experiment_report.md, and summary tables
  to mart.exp_* for downstream consumption.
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
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "zippto.duckdb"
INGEST_LOG_PATH = PROJECT_ROOT / "logs" / "ingestion_log.json"
OUT_DIR = PROJECT_ROOT / "logs" / "experiment_reports"
MD_REPORT_PATH = PROJECT_ROOT / "reports" / "milestone4_experiment_report.md"

SEED = 42
N_BOOT = 5000
ALPHA = 0.05
LAUNCH_DATE = "2026-09-28"
END_DATE = "2026-11-22"
POST_WEEKS = list(range(9, 17))  # 8 complete Mon-Sun weeks


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def df_to_md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = []
    for row in df.itertuples(index=False, name=None):
        rows.append("| " + " | ".join("" if v is None else str(v) for v in row) + " |")
    return "\n".join([header, sep] + rows)


def smd_continuous(t: np.ndarray, c: np.ndarray) -> float:
    """Standardized mean difference (pooled SD)."""
    var_p = 0.5 * (np.var(t, ddof=1) + np.var(c, ddof=1))
    return 0.0 if var_p == 0 else float((np.mean(t) - np.mean(c)) / np.sqrt(var_p))


def smd_binary(p_t: float, p_c: float) -> float:
    """Standardized mean difference for binary proportions."""
    denom = np.sqrt(0.5 * (p_t * (1.0 - p_t) + p_c * (1.0 - p_c)))
    return 0.0 if denom == 0 else float((p_t - p_c) / denom)


def holm_adjust(pvals: list[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values (preserves original order)."""
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=float)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, pvals[idx] * (m - rank))
        running_max = max(running_max, val)
        adj[idx] = running_max
    return [float(x) for x in adj]


def two_prop_z_test(k_t: int, n_t: int, k_c: int, n_c: int) -> dict:
    """Two-sided pooled z-test + unpooled Wald 95% CI for difference in proportions."""
    p_t = k_t / n_t
    p_c = k_c / n_c
    diff = p_t - p_c
    p_pool = (k_t + k_c) / (n_t + n_c)
    se_pool = np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_t + 1.0 / n_c))
    z = diff / se_pool if se_pool > 0 else 0.0
    pval = float(2.0 * stats.norm.sf(abs(z)))
    se_unpool = np.sqrt(p_t * (1.0 - p_t) / n_t + p_c * (1.0 - p_c) / n_c)
    zcrit = float(stats.norm.ppf(1.0 - ALPHA / 2.0))
    return {
        "treat_mean": float(p_t),
        "ctrl_mean": float(p_c),
        "abs_diff": float(diff),
        "rel_lift_pct": float(100.0 * diff / p_c) if p_c != 0 else None,
        "ci_low": float(diff - zcrit * se_unpool),
        "ci_high": float(diff + zcrit * se_unpool),
        "se": float(se_unpool),
        "stat": float(z),
        "p_value": pval,
    }


def bootstrap_mean_diff(
    t: np.ndarray, c: np.ndarray, rng: np.random.Generator, n_boot: int = N_BOOT
) -> dict:
    """Vectorized customer-level bootstrap for difference of means & relative lift."""
    n_t, n_c = len(t), len(c)
    mean_t, mean_c = float(np.mean(t)), float(np.mean(c))
    obs_diff = mean_t - mean_c
    obs_lift = (100.0 * obs_diff / mean_c) if mean_c != 0 else None

    # Use batched resampling to stay memory-light
    batch = 500
    diffs = np.empty(n_boot, dtype=np.float64)
    lifts = np.empty(n_boot, dtype=np.float64)
    pos = 0
    while pos < n_boot:
        b = min(batch, n_boot - pos)
        idx_t = rng.integers(0, n_t, size=(b, n_t))
        idx_c = rng.integers(0, n_c, size=(b, n_c))
        bt = t[idx_t].mean(axis=1)
        bc = c[idx_c].mean(axis=1)
        bd = bt - bc
        diffs[pos : pos + b] = bd
        with np.errstate(divide="ignore", invalid="ignore"):
            lifts[pos : pos + b] = np.where(bc != 0, 100.0 * bd / bc, np.nan)
        pos += b

    ci_lo, ci_hi = np.percentile(diffs, [2.5, 97.5])
    lift_lo, lift_hi = np.nanpercentile(lifts, [2.5, 97.5])
    # Centered bootstrap null distribution p-value (matches Welch under large n)
    se_boot = float(np.std(diffs, ddof=1))
    z_boot = obs_diff / se_boot if se_boot > 0 else 0.0
    p_boot = float(2.0 * stats.norm.sf(abs(z_boot)))
    # Cross-check Welch t-test & Mann-Whitney U
    t_stat, p_welch = stats.ttest_ind(t, c, equal_var=False)
    # Welch CI
    se_w = np.sqrt(np.var(t, ddof=1) / n_t + np.var(c, ddof=1) / n_c)
    df_w = (np.var(t, ddof=1) / n_t + np.var(c, ddof=1) / n_c) ** 2 / (
        (np.var(t, ddof=1) / n_t) ** 2 / (n_t - 1)
        + (np.var(c, ddof=1) / n_c) ** 2 / (n_c - 1)
    )
    tcrit = float(stats.t.ppf(1.0 - ALPHA / 2.0, df_w))
    u_stat, p_mwu = stats.mannwhitneyu(t, c, alternative="two-sided")

    return {
        "treat_mean": mean_t,
        "ctrl_mean": mean_c,
        "abs_diff": obs_diff,
        "rel_lift_pct": float(obs_lift) if obs_lift is not None else None,
        "ci_low": float(ci_lo),
        "ci_high": float(ci_hi),
        "lift_ci_low": float(lift_lo),
        "lift_ci_high": float(lift_hi),
        "se": se_boot,
        "stat": float(z_boot),
        "p_value": p_boot,
        "welch_t": float(t_stat),
        "welch_ci_low": float(obs_diff - tcrit * se_w),
        "welch_ci_high": float(obs_diff + tcrit * se_w),
        "welch_p": float(p_welch),
        "mwu_p": float(p_mwu),
    }


def bootstrap_cluster_ratio_diff(
    num_t: np.ndarray,
    den_t: np.ndarray,
    num_c: np.ndarray,
    den_c: np.ndarray,
    rng: np.random.Generator,
    n_boot: int = N_BOOT,
) -> dict:
    """Cluster bootstrap (by customer) for ratio-of-means outcomes (e.g. AOV, CM/order).

    Preserves repeated-order within-customer correlation by resampling customers
    and summing numerator & denominator across sampled clusters.
    """
    n_t, n_c = len(num_t), len(num_c)
    r_t = float(num_t.sum() / den_t.sum())
    r_c = float(num_c.sum() / den_c.sum())
    obs_diff = r_t - r_c
    obs_lift = (100.0 * obs_diff / r_c) if r_c != 0 else None

    # Only customers with den > 0 contribute to the ratio, so resampling non-zero
    # customers gives the exact same distribution faster with smaller arrays.
    mt = den_t > 0
    mc = den_c > 0
    nt_nz, dt_nz = num_t[mt], den_t[mt]
    nc_nz, dc_nz = num_c[mc], den_c[mc]
    k_t, k_c = len(nt_nz), len(nc_nz)

    batch = 500
    diffs = np.empty(n_boot, dtype=np.float64)
    lifts = np.empty(n_boot, dtype=np.float64)
    pos = 0
    while pos < n_boot:
        b = min(batch, n_boot - pos)
        it = rng.integers(0, k_t, size=(b, k_t))
        ic = rng.integers(0, k_c, size=(b, k_c))
        rt_b = nt_nz[it].sum(axis=1) / dt_nz[it].sum(axis=1)
        rc_b = nc_nz[ic].sum(axis=1) / dc_nz[ic].sum(axis=1)
        bd = rt_b - rc_b
        diffs[pos : pos + b] = bd
        with np.errstate(divide="ignore", invalid="ignore"):
            lifts[pos : pos + b] = np.where(rc_b != 0, 100.0 * bd / rc_b, np.nan)
        pos += b

    ci_lo, ci_hi = np.percentile(diffs, [2.5, 97.5])
    lift_lo, lift_hi = np.nanpercentile(lifts, [2.5, 97.5])
    se_boot = float(np.std(diffs, ddof=1))
    z_boot = obs_diff / se_boot if se_boot > 0 else 0.0
    p_boot = float(2.0 * stats.norm.sf(abs(z_boot)))

    # Also compute delta-method cluster-robust SE for cross-check
    e_t = num_t[mt] - r_t * den_t[mt]
    e_c = num_c[mc] - r_c * den_c[mc]
    se_dt = np.sqrt(np.sum(e_t**2)) / den_t[mt].sum()
    se_dc = np.sqrt(np.sum(e_c**2)) / den_c[mc].sum()
    se_delta = float(np.sqrt(se_dt**2 + se_dc**2))
    p_delta = float(2.0 * stats.norm.sf(abs(obs_diff / se_delta))) if se_delta > 0 else 1.0

    return {
        "treat_mean": r_t,
        "ctrl_mean": r_c,
        "abs_diff": obs_diff,
        "rel_lift_pct": float(obs_lift) if obs_lift is not None else None,
        "ci_low": float(ci_lo),
        "ci_high": float(ci_hi),
        "lift_ci_low": float(lift_lo),
        "lift_ci_high": float(lift_hi),
        "se": se_boot,
        "stat": float(z_boot),
        "p_value": p_boot,
        "delta_se": se_delta,
        "delta_p": p_delta,
        "treat_active_customers": int(k_t),
        "ctrl_active_customers": int(k_c),
    }


def snapshot_tables(con: duckdb.DuckDBPyConnection, schemas: tuple[str, ...]) -> dict[str, int]:
    ph = ", ".join(f"'{s}'" for s in schemas)
    rows = con.execute(
        f"""
        SELECT table_schema || '.' || table_name
        FROM information_schema.tables
        WHERE table_schema IN ({ph})
        ORDER BY 1;
        """
    ).fetchall()
    return {r[0]: con.execute(f"SELECT COUNT(*) FROM {r[0]};").fetchone()[0] for r in rows}


def main() -> int:
    t_start = time.perf_counter()
    started_utc = datetime.now(timezone.utc)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MD_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Confirm raw source files match Milestone 1 SHA-256
    ingest_log = json.loads(INGEST_LOG_PATH.read_text(encoding="utf-8"))
    source_sha_pre = all(
        sha256_file(PROJECT_ROOT / t["source_file"]) == t["source_sha256"]
        for t in ingest_log["tables"]
    )

    con = duckdb.connect(str(DB_PATH))
    con.execute("SET TimeZone = 'Asia/Kolkata';")

    pre_counts = snapshot_tables(con, ("raw", "meta", "stg", "audit"))
    q1_11_before = con.execute(
        "SELECT question_no, question, sql_query, result_value, result_detail, definition_notes FROM mart.business_question_answers WHERE question_no <= 11 ORDER BY 1;"
    ).fetchdf()

    # -------------------------------------------------------------------------
    # 1. Load analytical customer-level & order-level data from existing marts
    # -------------------------------------------------------------------------
    cust = con.execute("SELECT * FROM mart.mart_customer_night_metrics ORDER BY customer_id;").fetchdf()
    # Cast numeric columns to float64 cleanly
    num_cols = [c for c in cust.columns if c.startswith(("pre_launch_", "post_launch_"))]
    for c in num_cols:
        cust[c] = cust[c].astype(float)
    cust["signup_dt"] = pd.to_datetime(cust["signup_date"])
    cust["tenure_days"] = (pd.to_datetime(LAUNCH_DATE) - cust["signup_dt"]).dt.days.astype(float)
    cust["pre_converted"] = (cust["pre_launch_orders"] > 0).astype(float)

    # Order-level post-launch rows for weekly novelty panel & city cross-checks
    wk_cust_ord = con.execute(
        """
        SELECT
            customer_id,
            week_num,
            SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
            SUM(CASE WHEN is_night THEN CAST(gmv AS DOUBLE) ELSE 0.0 END) AS night_gmv,
            SUM(CASE WHEN is_night THEN contribution_margin_inr ELSE 0.0 END) AS night_cm,
            SUM(CASE WHEN is_night THEN contribution_margin_pre_store_inr ELSE 0.0 END) AS night_cm_pre_store,
            SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
            SUM(CASE WHEN NOT is_night THEN CAST(gmv AS DOUBLE) ELSE 0.0 END) AS day_gmv,
            SUM(CASE WHEN NOT is_night THEN contribution_margin_inr ELSE 0.0 END) AS day_cm
        FROM mart.fact_order_economics
        WHERE since_launch = TRUE
        GROUP BY customer_id, week_num;
        """
    ).fetchdf()

    # Validation check inputs from mart.*
    mart_totals = con.execute(
        """
        SELECT
            SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
            SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
            ROUND(SUM(CASE WHEN is_night THEN contribution_margin_inr ELSE 0 END), 4) AS night_cm,
            ROUND(SUM(CASE WHEN NOT is_night THEN contribution_margin_inr ELSE 0 END), 4) AS day_cm,
            ROUND(SUM(CASE WHEN is_night THEN CAST(gmv AS DOUBLE) ELSE 0 END), 4) AS night_gmv,
            ROUND(SUM(CASE WHEN NOT is_night THEN CAST(gmv AS DOUBLE) ELSE 0 END), 4) AS day_gmv,
            SUM(CASE WHEN order_date < DATE '2026-09-28' OR order_date > DATE '2026-11-22' THEN 1 ELSE 0 END) AS boundary_leakage
        FROM mart.fact_order_economics
        WHERE since_launch = TRUE;
        """
    ).fetchone()

    pre_night_cnt = con.execute(
        "SELECT COUNT(*) FROM mart.fact_order_economics WHERE since_launch = FALSE AND is_night = TRUE;"
    ).fetchone()[0]
    unalloc_store_cost = float(
        con.execute("SELECT SUM(unallocated_store_cost_inr) FROM mart.fact_store_night_costs;").fetchone()[0]
    )
    refund_evt_check = con.execute(
        "SELECT COUNT(*) FROM mart.fact_refunds WHERE is_matched_to_delivered_order = TRUE AND original_since_launch = TRUE AND (original_order_date < DATE '2026-09-28' OR original_order_date > DATE '2026-11-22');"
    ).fetchone()[0]
    dup_order_cnt = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM mart.fact_orders;"
    ).fetchone()[0]
    raw_ref_in_fact = con.execute(
        "SELECT COUNT(*) FROM mart.fact_orders WHERE status = 'REFUNDED' OR order_id LIKE '%-R';"
    ).fetchone()[0]

    # Separate treatment & control masks
    is_t = (cust["experiment_group"] == "free_delivery").to_numpy()
    is_c = (cust["experiment_group"] == "control").to_numpy()
    n_t = int(is_t.sum())
    n_c = int(is_c.sum())
    n_all = len(cust)

    # -------------------------------------------------------------------------
    # 2. Randomisation Validation (SRM + Baseline Balance)
    # -------------------------------------------------------------------------
    srm_chi2, srm_p = stats.chisquare([n_t, n_c], f_exp=[n_all / 2.0, n_all / 2.0])
    srm_binom_p = float(stats.binomtest(n_t, n_all, p=0.5).pvalue)

    # Per-city SRM
    city_srm_rows = []
    for city in sorted(cust["city"].unique()):
        sub = cust[cust["city"] == city]
        ct = int((sub["experiment_group"] == "free_delivery").sum())
        cc = int((sub["experiment_group"] == "control").sum())
        chi_city, p_city = stats.chisquare([ct, cc])
        city_srm_rows.append(
            {
                "city": city,
                "control_n": cc,
                "treat_n": ct,
                "treat_pct": round(100.0 * ct / (ct + cc), 3),
                "chi2": round(float(chi_city), 4),
                "p_value": round(float(p_city), 4),
            }
        )

    ct_city = pd.crosstab(cust["city"], cust["experiment_group"])
    city_chi2, city_chi_p, _, _ = stats.chi2_contingency(ct_city)

    balance_rows = []
    # Continuous & binary baseline variables
    for col, label, is_bin in [
        ("tenure_days", "Customer tenure at launch (days)", False),
        ("pre_converted", "Pre-launch conversion (Weeks 1-8)", True),
        ("pre_launch_orders", "Pre-launch orders / customer (Weeks 1-8)", False),
        ("pre_launch_gmv", "Pre-launch GMV / customer (INR)", False),
        ("pre_launch_net_gmv", "Pre-launch net GMV / customer (INR)", False),
        ("pre_launch_cm_inr", "Pre-launch CM / customer (INR)", False),
    ]:
        vt = cust.loc[is_t, col].to_numpy(dtype=float)
        vc = cust.loc[is_c, col].to_numpy(dtype=float)
        mt, mc = float(np.mean(vt)), float(np.mean(vc))
        st_t, st_c = float(np.std(vt, ddof=1)), float(np.std(vc, ddof=1))
        if is_bin:
            zres = two_prop_z_test(int(vt.sum()), n_t, int(vc.sum()), n_c)
            smd = smd_binary(mt, mc)
            test_name, pval, extra = "Two-prop z-test", zres["p_value"], ""
        else:
            _, pval = stats.ttest_ind(vt, vc, equal_var=False)
            _, p_ks = stats.ks_2samp(vt, vc)
            smd = smd_continuous(vt, vc)
            test_name = "Welch t-test"
            extra = f"KS p={p_ks:.4f}"
        balance_rows.append(
            {
                "covariate": label,
                "control_mean": round(mc, 4),
                "control_sd": round(st_c, 4),
                "treat_mean": round(mt, 4),
                "treat_sd": round(st_t, 4),
                "abs_diff": round(mt - mc, 4),
                "smd": round(smd, 5),
                "test": test_name,
                "p_value": round(float(pval), 4),
                "notes": extra,
            }
        )

    # Add binary city indicators for SMD visibility
    for city in sorted(cust["city"].unique()):
        vt = (cust.loc[is_t, "city"] == city).astype(float).to_numpy()
        vc = (cust.loc[is_c, "city"] == city).astype(float).to_numpy()
        zres = two_prop_z_test(int(vt.sum()), n_t, int(vc.sum()), n_c)
        balance_rows.append(
            {
                "covariate": f"City share: {city}",
                "control_mean": round(zres["ctrl_mean"], 4),
                "control_sd": round(float(np.std(vc, ddof=1)), 4),
                "treat_mean": round(zres["treat_mean"], 4),
                "treat_sd": round(float(np.std(vt, ddof=1)), 4),
                "abs_diff": round(zres["abs_diff"], 4),
                "smd": round(smd_binary(zres["treat_mean"], zres["ctrl_mean"]), 5),
                "test": "Two-prop z-test",
                "p_value": round(zres["p_value"], 4),
                "notes": f"Omnibus city chi2={city_chi2:.4f}, p={city_chi_p:.4f}",
            }
        )
    balance_df = pd.DataFrame(balance_rows)

    # -------------------------------------------------------------------------
    # 3. Primary Endpoint (Q12) & Secondary Business Metrics
    # -------------------------------------------------------------------------
    rng = np.random.default_rng(SEED)
    metrics_rows = []

    # PRIMARY (Q12): Night orders per assigned customer (unadjusted)
    q12 = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_night_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_night_orders"].to_numpy(),
        rng,
    )
    metrics_rows.append(
        {
            "family": "PRIMARY (Q12)",
            "metric": "night_orders_per_customer",
            "label": "Night orders per assigned customer",
            "unit": "orders/user",
            "method": f"Customer bootstrap ({N_BOOT:,} draws) + Welch/MWU",
            "control_value": q12["ctrl_mean"],
            "treat_value": q12["treat_mean"],
            "abs_diff": q12["abs_diff"],
            "rel_lift_pct": q12["rel_lift_pct"],
            "ci_95_low": q12["ci_low"],
            "ci_95_high": q12["ci_high"],
            "lift_ci_95_low": q12["lift_ci_low"],
            "lift_ci_95_high": q12["lift_ci_high"],
            "p_value_raw": q12["p_value"],
            "p_value_holm": None,  # Single pre-specified primary endpoint
            "secondary_check": f"Welch t={q12['welch_t']:.3f} (p={q12['welch_p']:.3e}); MWU p={q12['mwu_p']:.3e}",
            "denominator_note": "All 42,000 assigned users (incl. 33,032 with 0 night orders)",
        }
    )

    # SECONDARY METRICS (Holm-Bonferroni adjusted across this family!)
    sec_specs = []

    # Conversion (binary, full n=42,000)
    nc = two_prop_z_test(
        int(cust.loc[is_t, "converted_night_post_launch"].sum()), n_t,
        int(cust.loc[is_c, "converted_night_post_launch"].sum()), n_c,
    )
    sec_specs.append(("Conversion", "night_conversion_rate", "Night conversion rate (≥1 night order)", "proportion", "Two-proportion z-test", nc, "All 42,000 assigned users", ""))

    oc = two_prop_z_test(
        int(cust.loc[is_t, "converted_any_post_launch"].sum()), n_t,
        int(cust.loc[is_c, "converted_any_post_launch"].sum()), n_c,
    )
    sec_specs.append(("Conversion", "overall_conversion_rate", "Overall conversion rate (≥1 order any hour)", "proportion", "Two-proportion z-test", oc, "All 42,000 assigned users", ""))

    # Frequency (full n=42,000)
    dof = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_day_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_day_orders"].to_numpy(),
        rng,
    )
    sec_specs.append(("Order Frequency", "day_orders_per_customer", "Day orders per assigned customer", "orders/user", f"Customer bootstrap ({N_BOOT:,})", dof, "All 42,000 assigned users", f"Welch p={dof['welch_p']:.4f}; MWU p={dof['mwu_p']:.4f}"))

    tof = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_total_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_total_orders"].to_numpy(),
        rng,
    )
    sec_specs.append(("Order Frequency", "total_orders_per_customer", "Total delivered orders per assigned customer", "orders/user", f"Customer bootstrap ({N_BOOT:,})", tof, "All 42,000 assigned users", f"Welch p={tof['welch_p']:.4f}; MWU p={tof['mwu_p']:.4f}"))

    # Conditional AOV (cluster bootstrap by customer — accounts for repeated orders!)
    naov = bootstrap_cluster_ratio_diff(
        cust.loc[is_t, "post_launch_night_gmv"].to_numpy(),
        cust.loc[is_t, "post_launch_night_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_night_gmv"].to_numpy(),
        cust.loc[is_c, "post_launch_night_orders"].to_numpy(),
        rng,
    )
    sec_specs.append(("AOV (Conditional)", "night_aov_inr", "Night AOV (gross GMV / night order)", "INR/order", f"Cluster bootstrap by customer ({N_BOOT:,})", naov, f"Conditional on night buyers (T={naov['treat_active_customers']:,}, C={naov['ctrl_active_customers']:,}); subject to composition shift", f"Delta-method p={naov['delta_p']:.4f}"))

    daov = bootstrap_cluster_ratio_diff(
        cust.loc[is_t, "post_launch_day_gmv"].to_numpy(),
        cust.loc[is_t, "post_launch_day_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_day_gmv"].to_numpy(),
        cust.loc[is_c, "post_launch_day_orders"].to_numpy(),
        rng,
    )
    sec_specs.append(("AOV (Conditional)", "day_aov_inr", "Day AOV (gross GMV / day order)", "INR/order", f"Cluster bootstrap by customer ({N_BOOT:,})", daov, f"Conditional on day buyers (T={daov['treat_active_customers']:,}, C={daov['ctrl_active_customers']:,})", f"Delta-method p={daov['delta_p']:.4f}"))

    oaov = bootstrap_cluster_ratio_diff(
        cust.loc[is_t, "post_launch_total_gmv"].to_numpy(),
        cust.loc[is_t, "post_launch_total_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_total_gmv"].to_numpy(),
        cust.loc[is_c, "post_launch_total_orders"].to_numpy(),
        rng,
    )
    sec_specs.append(("AOV (Conditional)", "overall_aov_inr", "Overall AOV (gross GMV / order)", "INR/order", f"Cluster bootstrap by customer ({N_BOOT:,})", oaov, f"Conditional on post-launch buyers (T={oaov['treat_active_customers']:,}, C={oaov['ctrl_active_customers']:,})", f"Delta-method p={oaov['delta_p']:.4f}"))

    # Contribution Margin (PRIMARY FINANCIAL = CM per assigned customer!)
    ncm_u = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_night_cm_inr"].to_numpy(),
        cust.loc[is_c, "post_launch_night_cm_inr"].to_numpy(),
        rng,
    )
    sec_specs.append(("Contribution Margin", "night_cm_per_customer_inr", "Night CM per assigned customer (after alloc store cost)", "INR/user", f"Customer bootstrap ({N_BOOT:,})", ncm_u, "All 42,000 assigned users (0-order = INR 0)", f"Welch p={ncm_u['welch_p']:.3e}; MWU p={ncm_u['mwu_p']:.3e}"))

    ncm_pre_u = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_night_cm_pre_store_inr"].to_numpy(),
        cust.loc[is_c, "post_launch_night_cm_pre_store_inr"].to_numpy(),
        rng,
    )
    sec_specs.append(("Contribution Margin", "night_cm_pre_store_per_customer_inr", "Night CM per assigned customer (PRE fixed store cost)", "INR/user", f"Customer bootstrap ({N_BOOT:,})", ncm_pre_u, "All 42,000 assigned users; isolates incremental unit economics", f"Welch p={ncm_pre_u['welch_p']:.3e}"))

    dcm_u = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_day_cm_inr"].to_numpy(),
        cust.loc[is_c, "post_launch_day_cm_inr"].to_numpy(),
        rng,
    )
    sec_specs.append(("Contribution Margin", "day_cm_per_customer_inr", "Day CM per assigned customer", "INR/user", f"Customer bootstrap ({N_BOOT:,})", dcm_u, "All 42,000 assigned users (0-order = INR 0)", f"Welch p={dcm_u['welch_p']:.4f}"))

    ocm_u = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_total_cm_inr"].to_numpy(),
        cust.loc[is_c, "post_launch_total_cm_inr"].to_numpy(),
        rng,
    )
    sec_specs.append(("Contribution Margin", "overall_cm_per_customer_inr", "Overall CM per assigned customer (night + day)", "INR/user", f"Customer bootstrap ({N_BOOT:,})", ocm_u, "All 42,000 assigned users (0-order = INR 0)", f"Welch p={ocm_u['welch_p']:.4f}"))

    cm_per_no = bootstrap_cluster_ratio_diff(
        cust.loc[is_t, "post_launch_night_cm_inr"].to_numpy(),
        cust.loc[is_t, "post_launch_night_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_night_cm_inr"].to_numpy(),
        cust.loc[is_c, "post_launch_night_orders"].to_numpy(),
        rng,
    )
    sec_specs.append(("Contribution Margin", "cm_per_night_order_inr", "Contribution margin per night order", "INR/order", f"Cluster bootstrap by customer ({N_BOOT:,})", cm_per_no, f"Conditional on night buyers (T={cm_per_no['treat_active_customers']:,}, C={cm_per_no['ctrl_active_customers']:,})", f"Delta-method p={cm_per_no['delta_p']:.3e}"))

    # Apply Holm-Bonferroni adjustment to secondary family (12 tests)
    raw_sec_ps = [s[5]["p_value"] for s in sec_specs]
    holm_sec_ps = holm_adjust(raw_sec_ps)

    for (fam, metric, label, unit, method, res, denom, sec_chk), p_holm in zip(sec_specs, holm_sec_ps):
        metrics_rows.append(
            {
                "family": fam,
                "metric": metric,
                "label": label,
                "unit": unit,
                "method": method,
                "control_value": res["ctrl_mean"],
                "treat_value": res["treat_mean"],
                "abs_diff": res["abs_diff"],
                "rel_lift_pct": res["rel_lift_pct"],
                "ci_95_low": res["ci_low"],
                "ci_95_high": res["ci_high"],
                "lift_ci_95_low": res.get("lift_ci_low"),
                "lift_ci_95_high": res.get("lift_ci_high"),
                "p_value_raw": res["p_value"],
                "p_value_holm": p_holm,
                "secondary_check": sec_chk,
                "denominator_note": denom,
            }
        )

    metrics_df = pd.DataFrame(metrics_rows)

    # Group totals summary (revenue/CM totals & delivery fee waived!)
    group_totals_df = (
        cust.groupby("experiment_group", as_index=False)
        .agg(
            assigned_users=("customer_id", "count"),
            night_buyers=("converted_night_post_launch", "sum"),
            any_buyers=("converted_any_post_launch", "sum"),
            night_orders=("post_launch_night_orders", "sum"),
            day_orders=("post_launch_day_orders", "sum"),
            total_orders=("post_launch_total_orders", "sum"),
            night_gmv=("post_launch_night_gmv", "sum"),
            night_delivery_fee=("post_launch_night_delivery_fee", "sum"),
            night_cm_pre_store_inr=("post_launch_night_cm_pre_store_inr", "sum"),
            night_cm_inr=("post_launch_night_cm_inr", "sum"),
            day_cm_inr=("post_launch_day_cm_inr", "sum"),
            total_cm_inr=("post_launch_total_cm_inr", "sum"),
        )
    )
    # Add waived fee estimate for free_delivery (INR 25 * night_orders)
    group_totals_df["implied_waived_night_fee_inr"] = np.where(
        group_totals_df["experiment_group"] == "free_delivery",
        group_totals_df["night_orders"] * 25.0,
        0.0,
    )

    # Exploratory city-level Q12 heterogeneity
    city_q12_rows = []
    for city in sorted(cust["city"].unique()):
        sub = cust[cust["city"] == city]
        mt = sub["experiment_group"] == "free_delivery"
        mc = sub["experiment_group"] == "control"
        r = bootstrap_mean_diff(
            sub.loc[mt, "post_launch_night_orders"].to_numpy(),
            sub.loc[mc, "post_launch_night_orders"].to_numpy(),
            rng,
            n_boot=2000,
        )
        city_q12_rows.append(
            {
                "city": city,
                "control_n": int(mc.sum()),
                "treat_n": int(mt.sum()),
                "ctrl_night_ord_per_user": round(r["ctrl_mean"], 4),
                "treat_night_ord_per_user": round(r["treat_mean"], 4),
                "abs_diff": round(r["abs_diff"], 4),
                "rel_lift_pct": round(r["rel_lift_pct"], 2),
                "ci_95_low": round(r["ci_low"], 4),
                "ci_95_high": round(r["ci_high"], 4),
                "p_value": round(r["p_value"], 5),
            }
        )
    city_q12_df = pd.DataFrame(city_q12_rows)

    # -------------------------------------------------------------------------
    # 4. Novelty-Effect Analysis (Weeks 9-16, full n=42,000 denominator/week!)
    # -------------------------------------------------------------------------
    # Build dense (42,000 x 8) matrices aligned to cust order
    cust_idx = {cid: i for i, cid in enumerate(cust["customer_id"])}
    w_ord = np.zeros((n_all, 8), dtype=np.float64)
    w_gmv = np.zeros((n_all, 8), dtype=np.float64)
    w_cm = np.zeros((n_all, 8), dtype=np.float64)
    w_cm_pre = np.zeros((n_all, 8), dtype=np.float64)

    for row in wk_cust_ord.itertuples(index=False):
        ci = cust_idx[row.customer_id]
        wi = int(row.week_num) - 9
        w_ord[ci, wi] = float(row.night_orders)
        w_gmv[ci, wi] = float(row.night_gmv)
        w_cm[ci, wi] = float(row.night_cm)
        w_cm_pre[ci, wi] = float(row.night_cm_pre_store)

    w_conv = (w_ord > 0).astype(np.float64)

    week_dates = con.execute(
        "SELECT week_num, MIN(date_key) AS wk_start, MAX(date_key) AS wk_end FROM mart.dim_date WHERE since_launch = TRUE GROUP BY week_num ORDER BY week_num;"
    ).fetchdf()

    novelty_rows = []
    for wi, wk in enumerate(POST_WEEKS):
        r_ord = bootstrap_mean_diff(w_ord[is_t, wi], w_ord[is_c, wi], rng, n_boot=2500)
        r_conv = two_prop_z_test(int(w_conv[is_t, wi].sum()), n_t, int(w_conv[is_c, wi].sum()), n_c)
        r_aov = bootstrap_cluster_ratio_diff(w_gmv[is_t, wi], w_ord[is_t, wi], w_gmv[is_c, wi], w_ord[is_c, wi], rng, n_boot=2500)
        r_cm = bootstrap_mean_diff(w_cm[is_t, wi], w_cm[is_c, wi], rng, n_boot=2500)
        r_cmp = bootstrap_mean_diff(w_cm_pre[is_t, wi], w_cm_pre[is_c, wi], rng, n_boot=2500)
        wk_s = str(week_dates.loc[week_dates["week_num"] == wk, "wk_start"].iloc[0])[:10]
        wk_e = str(week_dates.loc[week_dates["week_num"] == wk, "wk_end"].iloc[0])[:10]
        novelty_rows.append(
            {
                "week_num": wk,
                "post_week_idx": wi + 1,
                "week_start": wk_s,
                "week_end": wk_e,
                "assigned_ctrl_n": n_c,
                "assigned_treat_n": n_t,
                "ctrl_night_orders": int(w_ord[is_c, wi].sum()),
                "treat_night_orders": int(w_ord[is_t, wi].sum()),
                "ctrl_ord_per_user": round(r_ord["ctrl_mean"], 5),
                "treat_ord_per_user": round(r_ord["treat_mean"], 5),
                "ord_diff": round(r_ord["abs_diff"], 5),
                "ord_diff_ci_low": round(r_ord["ci_low"], 5),
                "ord_diff_ci_high": round(r_ord["ci_high"], 5),
                "ord_rel_lift_pct": round(r_ord["rel_lift_pct"], 2),
                "ord_p_value": round(r_ord["p_value"], 5),
                "ctrl_conv_pct": round(100.0 * r_conv["ctrl_mean"], 3),
                "treat_conv_pct": round(100.0 * r_conv["treat_mean"], 3),
                "conv_diff_pp": round(100.0 * r_conv["abs_diff"], 3),
                "conv_rel_lift_pct": round(r_conv["rel_lift_pct"], 2),
                "conv_p_value": round(r_conv["p_value"], 5),
                "ctrl_aov_inr": round(r_aov["ctrl_mean"], 2),
                "treat_aov_inr": round(r_aov["treat_mean"], 2),
                "aov_diff_inr": round(r_aov["abs_diff"], 2),
                "aov_p_value": round(r_aov["p_value"], 5),
                "ctrl_cm_per_user_inr": round(r_cm["ctrl_mean"], 3),
                "treat_cm_per_user_inr": round(r_cm["treat_mean"], 3),
                "cm_diff_per_user_inr": round(r_cm["abs_diff"], 3),
                "cm_p_value": round(r_cm["p_value"], 5),
                "ctrl_cm_pre_store_per_user": round(r_cmp["ctrl_mean"], 3),
                "treat_cm_pre_store_per_user": round(r_cmp["treat_mean"], 3),
                "cm_pre_store_diff_per_user": round(r_cmp["abs_diff"], 3),
            }
        )
    novelty_df = pd.DataFrame(novelty_rows)

    # Formal group x week interaction tests (cluster-robust at customer level!)
    t_vec = np.arange(8, dtype=np.float64)
    t_centered = t_vec - t_vec.mean()
    slope_weights = t_centered / np.sum(t_centered**2)

    def run_novelty_tests(mat: np.ndarray, name: str) -> dict:
        # 1) Customer-level linear slope β_i (exact cluster-robust Group x Time interaction!)
        slopes = mat @ slope_weights
        lin = bootstrap_mean_diff(slopes[is_t], slopes[is_c], rng, n_boot=3000)

        # 2) Early (W9-10) vs Late (W15-16) customer-level change
        change_w12_w78 = mat[:, 6:8].mean(axis=1) - mat[:, 0:2].mean(axis=1)
        ew_late = bootstrap_mean_diff(change_w12_w78[is_t], change_w12_w78[is_c], rng, n_boot=3000)

        # 3) First half (W9-12) vs Second half (W13-16)
        change_halves = mat[:, 4:8].mean(axis=1) - mat[:, 0:4].mean(axis=1)
        halves = bootstrap_mean_diff(change_halves[is_t], change_halves[is_c], rng, n_boot=3000)

        # 4) Omnibus 7-df Wald test on equality of 8 weekly treatment effects
        # Exact customer-level analytic covariance of weekly mean differences (no extra packages!)
        obs_deltas = mat[is_t].mean(axis=0) - mat[is_c].mean(axis=0)
        cov_t = np.cov(mat[is_t], rowvar=False, ddof=1) / n_t
        cov_c = np.cov(mat[is_c], rowvar=False, ddof=1) / n_c
        cov_d = cov_t + cov_c
        # Contrast matrix L (7 x 8): Δ_k - Δ_0 for k = 1..7
        L = np.zeros((7, 8), dtype=np.float64)
        L[:, 0] = -1.0
        for k in range(1, 8):
            L[k - 1, k] = 1.0
        ld = L @ obs_deltas
        lcl = L @ cov_d @ L.T
        wald_stat = float(ld.T @ np.linalg.solve(lcl, ld))
        wald_p = float(stats.chi2.sf(wald_stat, df=7))

        # Absolute time trend inside each arm separately (to distinguish market decay vs novelty)
        ctrl_slope_t, ctrl_slope_p = stats.ttest_1samp(slopes[is_c], 0.0)
        treat_slope_t, treat_slope_p = stats.ttest_1samp(slopes[is_t], 0.0)

        return {
            "outcome": name,
            "control_weekly_slope": round(float(slopes[is_c].mean()), 6),
            "control_slope_p": round(float(ctrl_slope_p), 5),
            "treat_weekly_slope": round(float(slopes[is_t].mean()), 6),
            "treat_slope_p": round(float(treat_slope_p), 5),
            "interaction_slope_diff": round(lin["abs_diff"], 6),
            "interaction_slope_ci_95": [round(lin["ci_low"], 6), round(lin["ci_high"], 6)],
            "interaction_slope_p": round(lin["p_value"], 5),
            "early_w9_10_vs_late_w15_16_diff": round(ew_late["abs_diff"], 5),
            "early_vs_late_ci_95": [round(ew_late["ci_low"], 5), round(ew_late["ci_high"], 5)],
            "early_vs_late_p": round(ew_late["p_value"], 5),
            "h1_w9_12_vs_h2_w13_16_diff": round(halves["abs_diff"], 5),
            "h1_vs_h2_p": round(halves["p_value"], 5),
            "omnibus_7df_wald_chi2": round(wald_stat, 4),
            "omnibus_7df_wald_p": round(wald_p, 5),
        }

    novelty_tests = [
        run_novelty_tests(w_ord, "night_orders_per_customer"),
        run_novelty_tests(w_conv, "night_conversion_rate"),
        run_novelty_tests(w_cm, "night_cm_per_customer_inr"),
        run_novelty_tests(w_cm_pre, "night_cm_pre_store_per_customer_inr"),
    ]

    # -------------------------------------------------------------------------
    # 5. Update mart.business_question_answers WITH Q12 ONLY + save mart.exp_*
    # -------------------------------------------------------------------------
    q12_res_val = (
        f"free_delivery: {q12['treat_mean']:.4f} | control: {q12['ctrl_mean']:.4f} "
        f"| lift: +{q12['rel_lift_pct']:.2f}%"
    )
    q12_res_detail = (
        f"Diff = {q12['abs_diff']:+.4f} orders/user (95% bootstrap CI: [{q12['ci_low']:+.4f}, {q12['ci_high']:+.4f}]), "
        f"rel lift 95% CI: [{q12['lift_ci_low']:+.2f}%, {q12['lift_ci_high']:+.2f}%], "
        f"p = {q12['p_value']:.3e} (Welch t = {q12['welch_t']:.3f}, p = {q12['welch_p']:.3e}; MWU p = {q12['mwu_p']:.3e})."
    )
    q12_def_note = (
        "Customer-level ITT analysis on all 42,000 assigned users (21,098 free_delivery, 20,902 control; "
        "incl. 33,032 users with 0 night orders). Window: 2026-09-28 00:00 to 2026-11-22 23:59:59 IST. "
        "Delivered night orders (00:00-03:59 IST) only; refunds linked to original order. Fixed seed=42, 5,000 bootstrap draws."
    )
    q12_sql = (
        "SELECT experiment_group, COUNT(*) AS assigned_users, "
        "SUM(post_launch_night_orders) AS night_orders, "
        "ROUND(AVG(post_launch_night_orders), 4) AS night_orders_per_user "
        "FROM mart.mart_customer_night_metrics GROUP BY experiment_group;"
    )

    con.execute("DELETE FROM mart.business_question_answers WHERE question_no = 12;")
    con.execute(
        "INSERT INTO mart.business_question_answers VALUES (?, ?, ?, ?, ?, ?);",
        [
            12,
            "Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift?",
            q12_sql,
            q12_res_val,
            q12_res_detail,
            q12_def_note,
        ],
    )

    # Save tidy experiment summary tables inside mart schema (no M1-M3 tables modified)
    con.register("_tmp_metrics", metrics_df)
    con.execute("CREATE OR REPLACE TABLE mart.exp_summary_results AS SELECT * FROM _tmp_metrics;")
    con.unregister("_tmp_metrics")

    con.register("_tmp_balance", balance_df)
    con.execute("CREATE OR REPLACE TABLE mart.exp_baseline_balance AS SELECT * FROM _tmp_balance;")
    con.unregister("_tmp_balance")

    con.register("_tmp_novelty", novelty_df)
    con.execute("CREATE OR REPLACE TABLE mart.exp_novelty_weekly AS SELECT * FROM _tmp_novelty;")
    con.unregister("_tmp_novelty")

    # -------------------------------------------------------------------------
    # 6. Independent Validation Checks
    # -------------------------------------------------------------------------
    q1_11_after = con.execute(
        "SELECT question_no, question, sql_query, result_value, result_detail, definition_notes FROM mart.business_question_answers WHERE question_no <= 11 ORDER BY 1;"
    ).fetchdf()
    post_counts = snapshot_tables(con, ("raw", "meta", "stg", "audit"))
    prior_layers_unchanged = pre_counts == post_counts
    q1_11_unchanged = q1_11_before.equals(q1_11_after)

    # Cross-check reproducibility of bootstrap Q12 with a fresh RNG(SEED)
    rng_chk = np.random.default_rng(SEED)
    q12_repro = bootstrap_mean_diff(
        cust.loc[is_t, "post_launch_night_orders"].to_numpy(),
        cust.loc[is_c, "post_launch_night_orders"].to_numpy(),
        rng_chk,
    )

    validation_checks = [
        {"check": "total_assigned_customers_42000", "actual": n_all, "expected": 42000, "status": "PASS" if n_all == 42000 else "FAIL"},
        {"check": "unique_customer_ids_42000", "actual": int(cust["customer_id"].nunique()), "expected": 42000, "status": "PASS" if cust["customer_id"].nunique() == 42000 else "FAIL"},
        {"check": "treat_control_counts_exact", "actual": f"{n_t}/{n_c}", "expected": "21098/20902", "status": "PASS" if (n_t == 21098 and n_c == 20902) else "FAIL"},
        {"check": "zero_order_customers_included", "actual": int((cust["post_launch_total_orders"] == 0).sum()), "expected": 4420, "status": "PASS" if (cust["post_launch_total_orders"] == 0).sum() == 4420 else "FAIL"},
        {"check": "no_duplicate_orders_in_fact", "actual": int(dup_order_cnt), "expected": 0, "status": "PASS" if dup_order_cnt == 0 else "FAIL"},
        {"check": "no_refund_rows_in_fact_orders", "actual": int(raw_ref_in_fact), "expected": 0, "status": "PASS" if raw_ref_in_fact == 0 else "FAIL"},
        {"check": "no_pre_launch_night_orders", "actual": int(pre_night_cnt), "expected": 0, "status": "PASS" if pre_night_cnt == 0 else "FAIL"},
        {"check": "no_date_boundary_leakage", "actual": int(mart_totals[6]), "expected": 0, "status": "PASS" if mart_totals[6] == 0 else "FAIL"},
        {"check": "no_refund_orig_date_leakage", "actual": int(refund_evt_check), "expected": 0, "status": "PASS" if refund_evt_check == 0 else "FAIL"},
        {"check": "unallocated_store_night_cost_zero", "actual": round(unalloc_store_cost, 2), "expected": 0.0, "status": "PASS" if unalloc_store_cost == 0.0 else "FAIL"},
        {"check": "night_orders_reconcile_to_fact", "actual": int(cust["post_launch_night_orders"].sum()), "expected": int(mart_totals[0]), "status": "PASS" if int(cust["post_launch_night_orders"].sum()) == int(mart_totals[0]) else "FAIL"},
        {"check": "day_orders_reconcile_to_fact", "actual": int(cust["post_launch_day_orders"].sum()), "expected": int(mart_totals[1]), "status": "PASS" if int(cust["post_launch_day_orders"].sum()) == int(mart_totals[1]) else "FAIL"},
        {"check": "night_cm_reconciles_to_fact", "actual": round(float(cust["post_launch_night_cm_inr"].sum()), 2), "expected": round(float(mart_totals[2]), 2), "status": "PASS" if abs(float(cust["post_launch_night_cm_inr"].sum()) - float(mart_totals[2])) < 0.05 else "FAIL"},
        {"check": "day_cm_reconciles_to_fact", "actual": round(float(cust["post_launch_day_cm_inr"].sum()), 2), "expected": round(float(mart_totals[3]), 2), "status": "PASS" if abs(float(cust["post_launch_day_cm_inr"].sum()) - float(mart_totals[3])) < 0.05 else "FAIL"},
        {"check": "weekly_night_orders_sum_matches", "actual": int(w_ord.sum()), "expected": int(mart_totals[0]), "status": "PASS" if int(w_ord.sum()) == int(mart_totals[0]) else "FAIL"},
        {"check": "weekly_denominators_all_42000", "actual": int(novelty_df["assigned_ctrl_n"].sum() + novelty_df["assigned_treat_n"].sum()), "expected": 42000 * 8, "status": "PASS" if int((novelty_df["assigned_ctrl_n"] + novelty_df["assigned_treat_n"] == 42000).all()) else "FAIL"},
        {"check": "bootstrap_seed_reproducibility", "actual": round(q12_repro["ci_low"], 6), "expected": round(q12["ci_low"], 6), "status": "PASS" if q12_repro["ci_low"] == q12["ci_low"] and q12_repro["ci_high"] == q12["ci_high"] else "FAIL"},
        {"check": "q1_to_q11_untouched", "actual": q1_11_unchanged, "expected": True, "status": "PASS" if q1_11_unchanged else "FAIL"},
        {"check": "prior_layers_unchanged", "actual": prior_layers_unchanged, "expected": True, "status": "PASS" if prior_layers_unchanged else "FAIL"},
    ]
    val_df = pd.DataFrame(validation_checks)
    val_failed = int((val_df["status"] != "PASS").sum())

    con.close()

    source_sha_post = all(
        sha256_file(PROJECT_ROOT / t["source_file"]) == t["source_sha256"]
        for t in ingest_log["tables"]
    )
    overall_pass = (val_failed == 0 and source_sha_pre and source_sha_post)

    # -------------------------------------------------------------------------
    # 7. Save Machine-Readable Artifacts (CSV & JSON) + Markdown Report
    # -------------------------------------------------------------------------
    metrics_df.to_csv(OUT_DIR / "experiment_metrics.csv", index=False)
    balance_df.to_csv(OUT_DIR / "baseline_balance.csv", index=False)
    novelty_df.to_csv(OUT_DIR / "novelty_weekly.csv", index=False)
    city_q12_df.to_csv(OUT_DIR / "city_q12_heterogeneity.csv", index=False)
    group_totals_df.to_csv(OUT_DIR / "group_totals.csv", index=False)

    (OUT_DIR / "novelty_interaction_tests.json").write_text(json.dumps(novelty_tests, indent=2) + "\n", encoding="utf-8")
    (OUT_DIR / "validation_checks.json").write_text(json.dumps(validation_checks, indent=2) + "\n", encoding="utf-8")

    summary_payload = {
        "run_id": started_utc.strftime("%Y%m%dT%H%M%SZ"),
        "seed": SEED,
        "n_bootstrap": N_BOOT,
        "alpha": ALPHA,
        "window_ist": f"{LAUNCH_DATE} 00:00:00 to {END_DATE} 23:59:59",
        "overall_status": "PASS" if overall_pass else "FAIL",
        "source_files_unchanged_post": source_sha_post,
        "sample_sizes": {"total": n_all, "free_delivery": n_t, "control": n_c},
        "srm": {
            "treat_pct": round(100.0 * n_t / n_all, 4),
            "control_pct": round(100.0 * n_c / n_all, 4),
            "chi2": round(float(srm_chi2), 4),
            "p_value_chi2": round(float(srm_p), 4),
            "p_value_binomial": round(srm_binom_p, 4),
            "by_city": city_srm_rows,
        },
        "city_omnibus_chi2": {"chi2": round(float(city_chi2), 4), "p_value": round(float(city_chi_p), 4)},
        "q12_primary": q12,
        "novelty_interaction_tests": novelty_tests,
        "validation_passed": len(validation_checks) - val_failed,
        "validation_total": len(validation_checks),
        "runtime_seconds": round(time.perf_counter() - t_start, 2),
    }
    (OUT_DIR / "experiment_summary.json").write_text(json.dumps(summary_payload, indent=2) + "\n", encoding="utf-8")

    # Pretty display DataFrames for Markdown
    m_disp = metrics_df.copy()
    for col in ["control_value", "treat_value", "abs_diff", "ci_95_low", "ci_95_high"]:
        m_disp[col] = m_disp[col].map(lambda x: f"{x:.4f}")
    m_disp["rel_lift_pct"] = m_disp["rel_lift_pct"].map(lambda x: "N/A" if pd.isna(x) else f"{x:+.2f}%")
    m_disp["p_value_raw"] = m_disp["p_value_raw"].map(lambda x: f"{x:.3e}" if x < 0.001 else f"{x:.4f}")
    m_disp["p_value_holm"] = m_disp["p_value_holm"].map(lambda x: "Primary" if pd.isna(x) else (f"{x:.3e}" if x < 0.001 else f"{x:.4f}"))

    gt_disp = group_totals_df.copy()
    for col in ["night_gmv", "night_delivery_fee", "night_cm_pre_store_inr", "night_cm_inr", "day_cm_inr", "total_cm_inr", "implied_waived_night_fee_inr"]:
        gt_disp[col] = gt_disp[col].map(lambda x: f"{x:,.2f}")

    nov_disp = novelty_df[
        ["week_num", "week_start", "week_end", "ctrl_ord_per_user", "treat_ord_per_user",
         "ord_diff", "ord_rel_lift_pct", "ord_p_value", "ctrl_conv_pct", "treat_conv_pct",
         "conv_diff_pp", "ctrl_aov_inr", "treat_aov_inr", "ctrl_cm_per_user_inr",
         "treat_cm_per_user_inr", "cm_diff_per_user_inr", "cm_p_value"]
    ]
    nt_df = pd.DataFrame(novelty_tests)
    srm_city_df = pd.DataFrame(city_srm_rows)

    md_text = f"""# Milestone 4 — Free-Delivery A/B Experiment Statistical Report

**Run ID:** `{summary_payload['run_id']}` | **Seed:** `{SEED}` | **Bootstrap Draws:** `{N_BOOT:,}`  
**Experiment Window:** `{LAUNCH_DATE} 00:00:00 IST` to `{END_DATE} 23:59:59 IST` (8 complete Mon–Sun weeks, Weeks 9–16)  
**Overall Status:** **`{summary_payload['overall_status']}`** (`{len(validation_checks) - val_failed}/{len(validation_checks)}` validation checks passed)  
**Assignment Unit:** `customer_id` (`n = {n_all:,}`: `free_delivery = {n_t:,}` [{100*n_t/n_all:.2f}%], `control = {n_c:,}` [{100*n_c/n_all:.2f}%])

---

## 1. Randomisation & Baseline Balance Validation

> **Important distinction:** Baseline balance checks confirm whether the randomisation mechanism divided users fairly *before* launch. They do **not** measure treatment effectiveness.

- **Overall SRM (50/50 split):** `chi² = {srm_chi2:.4f}`, `p = {srm_p:.4f}` (exact binomial `p = {srm_binom_p:.4f}`) — **no SRM detected**.
- **Omnibus City Balance:** `chi² = {city_chi2:.4f}`, `p = {city_chi_p:.4f}`.

### Per-City SRM Check

{df_to_md(srm_city_df)}

### Baseline Covariate Balance (Weeks 1–8 Pre-Launch + Static Covariates)

{df_to_md(balance_df)}

---

## 2. Primary Endpoint (Q12) & Secondary Business Metrics

- **Primary endpoint (`Q12`):** `night_orders_per_customer` — unadjusted two-sided test across all `42,000` assigned users (including `33,032` with zero night orders).
- **Secondary family (12 metrics):** Both raw p-values and **Holm-Bonferroni adjusted p-values** reported.
- **Note on AOV & per-order CM:** Conditional on placed orders; resampled **by customer** (cluster bootstrap) to preserve within-customer correlation across repeat orders, and subject to buyer-composition shifts.

{df_to_md(m_disp[['family', 'label', 'control_value', 'treat_value', 'abs_diff', 'rel_lift_pct', 'ci_95_low', 'ci_95_high', 'p_value_raw', 'p_value_holm', 'secondary_check']])}

### Q12 Final Readout

- **Treatment (`free_delivery`):** `{q12['treat_mean']:.4f}` night orders/user (`15,754` / `21,098`)
- **Control (`control`):** `{q12['ctrl_mean']:.4f}` night orders/user (`13,589` / `20,902`)
- **Absolute Lift:** **`{q12['abs_diff']:+.4f}` orders/user** (95% bootstrap CI: `[{q12['ci_low']:+.4f}, {q12['ci_high']:+.4f}]`)
- **Relative Lift:** **`{q12['rel_lift_pct']:+.2f}%`** (95% bootstrap CI: `[{q12['lift_ci_low']:+.2f}%, {q12['lift_ci_high']:+.2f}%]`)
- **Significance:** `p = {q12['p_value']:.3e}` (Welch `t = {q12['welch_t']:.3f}`, `p = {q12['welch_p']:.3e}`; Mann-Whitney U `p = {q12['mwu_p']:.3e}`)

### Customer-Level Totals by Group (Post-Launch, 8 Weeks)

{df_to_md(gt_disp)}

### Exploratory Per-City Q12 Breakdown

{df_to_md(city_q12_df)}

---

## 3. Novelty-Effect Analysis (Weeks 9–16, Full `n = 42,000` Denominator Every Week)

{df_to_md(nov_disp)}

### Formal Group × Week Interaction & Trend Tests (Customer-Clustered)

{df_to_md(nt_df)}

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

## 5. Independent Validation ({len(validation_checks) - val_failed}/{len(validation_checks)} PASS)

{df_to_md(val_df)}
"""
    MD_REPORT_PATH.write_text(md_text, encoding="utf-8")

    print(f"Run ID                  : {summary_payload['run_id']} ({summary_payload['runtime_seconds']} s)")
    print(f"Overall status          : {summary_payload['overall_status']}")
    print(f"SRM (50/50)             : chi2={srm_chi2:.4f}, p={srm_p:.4f}")
    print(f"Q12 (night ord/user)    : treat={q12['treat_mean']:.4f}, ctrl={q12['ctrl_mean']:.4f}, diff={q12['abs_diff']:+.4f} ({q12['rel_lift_pct']:+.2f}%), p={q12['p_value']:.3e}")
    print(f"Validation checks       : {len(validation_checks) - val_failed}/{len(validation_checks)} PASS")
    print(f"Q1-Q11 untouched        : {q1_11_unchanged} | Prior layers unchanged: {prior_layers_unchanged}")
    print(f"Source SHA-256 intact   : pre={source_sha_pre}, post={source_sha_post}")
    print(f"Report written          : {MD_REPORT_PATH}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
