"""Page 3 — Free Delivery Experiment Analysis (Hero Page)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.charts import show_chart, style_fig
from dashboard.components.filters import FilterState
from dashboard.components.ui import (
    render_callout,
    render_download_csv,
    render_hero,
    render_insight,
    render_kpi_card,
    render_section,
)
from dashboard.config import PALETTE, fmt_inr, fmt_inr_compact, fmt_int, fmt_pct


def render(
    data: dict[str, pd.DataFrame],
    exp_json: dict,
    city_q12: pd.DataFrame,
    group_totals: pd.DataFrame,
    nov_tests: list[dict],
    f: FilterState,
) -> None:
    render_hero(
        "Randomized A/B Experiment · Free Night Delivery",
        "Did free night delivery build a profitable habit — or just subsidize demand?",
        "Customer-level intention-to-treat readout (n = 42,000 assigned users, Post-Launch Period: 28 Sep – 22 Nov 2026). Global sidebar filters do NOT alter validated experiment estimates.",
    )

    exp_res = data["exp_summary_results"].copy()
    bal_df = data["exp_baseline_balance"].copy()
    nov_df = data["exp_novelty_weekly"].copy()
    srm = exp_json.get("srm", {})
    q12 = exp_json.get("q12_primary", {})

    # ------------------------------------------------------------------
    # Section A: Experiment Overview & Randomisation Health
    # ------------------------------------------------------------------
    render_section("Experiment Overview & Randomisation Health", "Assigned 28 Sep 2026 · 8-week post-launch window · 00:00–03:59 IST ₹25 fee waived for treatment.")
    k1, k2, k3, k4 = st.columns(4)
    n_t = int(exp_json.get("sample_sizes", {}).get("free_delivery", 21098))
    n_c = int(exp_json.get("sample_sizes", {}).get("control", 20902))
    with k1:
        render_kpi_card("Treatment (free_delivery)", fmt_int(n_t), sub=f"{100*n_t/(n_t+n_c):.2f}% of assigned pool", badge="₹0 night fee", badge_tone="acc")
    with k2:
        render_kpi_card("Control (control)", fmt_int(n_c), sub=f"{100*n_c/(n_t+n_c):.2f}% of assigned pool", badge="₹25 night fee", badge_tone="neu")
    with k3:
        srm_p = float(srm.get("p_value_chi2", 0.0))
        render_kpi_card(
            "Randomisation Balance Check (50/50)", f"p = {srm_p:.4f}",
            sub=f"χ² = {srm.get('chi2', 0):.4f} · Observed 50.23% / 49.77%",
            badge="No significant difference", badge_tone="neu", value_tone="",
            tooltip="Checks whether treatment and control group sizes match the expected 50/50 split. A non-significant p-value does not prove exact equality.",
        )
    with k4:
        city_p = float(exp_json.get("city_omnibus_chi2", {}).get("p_value", 0.0))
        render_kpi_card(
            "Baseline City Balance", f"p = {city_p:.4f}",
            sub="Max |Baseline Difference| across all covariates = 0.031",
            badge="No significant difference", badge_tone="neu",
            tooltip="Omnibus check across all four cities before launch. Baseline checks assess randomisation quality, not treatment effectiveness.",
        )

    with st.expander("Inspect Randomisation Balance & Baseline Covariate Table (Pre-Launch Period)"):
        st.caption("Baseline checks validate randomisation quality *before* launch — they do not measure causal effect. Customer tenure (Baseline Difference −0.026, p = 0.0088) and pre-launch conversion (Baseline Difference +0.031, p = 0.0017) show small, statistically detectable differences at n = 42,000.")
        bal_disp = bal_df.rename(columns={"smd": "baseline_difference"})
        st.dataframe(bal_disp, hide_index=True, width="stretch")
        render_download_csv(bal_disp, "⬇ Download Baseline Balance (CSV)", "zippto_baseline_balance.csv", "dl_p3_bal")

    # ------------------------------------------------------------------
    # Section B: Primary Outcome — Q12 Hero Banner
    # ------------------------------------------------------------------
    render_section("Primary Endpoint — Q12", "Night orders per assigned customer (all 42,000 users, including 33,032 zero-night-order users).")
    q_row = exp_res[exp_res["metric"] == "night_orders_per_customer"].iloc[0]

    p1, p2, p3, p4 = st.columns(4)
    with p1:
        render_kpi_card("Control Mean", f"{q_row['control_value']:.4f}", sub="13,589 orders / 20,902 users", badge="Baseline", badge_tone="neu")
    with p2:
        render_kpi_card("Treatment Mean", f"{q_row['treat_value']:.4f}", sub="15,754 orders / 21,098 users", badge="free_delivery", badge_tone="acc", value_tone="accent")
    with p3:
        render_kpi_card("Relative Lift (Q12)", f"+{q_row['rel_lift_pct']:.2f}%", sub=f"Abs diff: +{q_row['abs_diff']:.4f} orders/user", badge=f"95% CI: [{q_row['lift_ci_95_low']:+.2f}%, {q_row['lift_ci_95_high']:+.2f}%]", badge_tone="pos", value_tone="pos")
    with p4:
        render_kpi_card(
            "Statistical Significance", f"p = {q_row['p_value_raw']:.2e}",
            sub=f"Diff 95% CI: [{q_row['ci_95_low']:+.4f}, {q_row['ci_95_high']:+.4f}]",
            badge="Statistically significant", badge_tone="pos", value_tone="pos",
            tooltip="Pooled Post-Launch Period two-sided test across all 42,000 assigned users.",
        )

    # Per-city Q12 heterogeneity chart
    if not city_q12.empty:
        cq = city_q12.sort_values("rel_lift_pct", ascending=True)
        fig_cq = go.Figure(
            go.Bar(
                y=cq["city"], x=cq["rel_lift_pct"], orientation="h",
                marker=dict(color=[PALETTE["treatment"] if p < 0.05 else PALETTE["control"] for p in cq["p_value"]], cornerradius=6),
                text=[f"+{v:.1f}% (p={p:.4f})" for v, p in zip(cq["rel_lift_pct"], cq["p_value"])],
                textposition="outside",
                hovertemplate="<b>%{y}</b><br>Rel Lift: +%{x:.2f}%<br>Ctrl: %{customdata[0]:.4f} | Treat: %{customdata[1]:.4f}<extra></extra>",
                customdata=list(zip(cq["ctrl_night_ord_per_user"], cq["treat_night_ord_per_user"])),
            )
        )
        style_fig(fig_cq, "Did the Q12 free-delivery lift vary across cities? (Exploratory)", "Relative lift (%) in night orders per assigned customer · Indigo = p < 0.05", height=250, x_title="Relative Lift (%)")
        fig_cq.update_layout(showlegend=False, hovermode="y", xaxis_range=[0, float(cq["rel_lift_pct"].max()) * 1.45])
        show_chart(fig_cq, key="p3_city_q12")

    # ------------------------------------------------------------------
    # Section C: Eight-Week Post-Launch Trend Analysis
    # ------------------------------------------------------------------
    render_section(
        "Eight-Week Trend Analysis (Post-Launch Period)",
        "Full n = 42,000 assigned-customer denominator every single week — shows how the treatment effect attenuates over time.",
    )
    nov_choice = st.radio(
        "Weekly outcome to inspect:",
        ["Night Orders / Assigned User", "Night Conversion Rate (%)", "Night Contribution Margin / User (₹)"],
        horizontal=True,
        key="p3_nov_metric",
    )

    wk_labels = [f"W{int(r.week_num)} ({str(r.week_start)[5:]})" for r in nov_df.itertuples()]
    nt_map = {t["outcome"]: t for t in nov_tests}

    fig_nov = go.Figure()
    if nov_choice == "Night Orders / Assigned User":
        c_y, t_y, y_t, lift_y = nov_df["ctrl_ord_per_user"], nov_df["treat_ord_per_user"], "Night Orders / User", nov_df["ord_rel_lift_pct"]
        t_stat = nt_map.get("night_orders_per_customer", {})
        c_fmt, diff_col = "%{y:.4f}", "ord_diff"
    elif nov_choice == "Night Conversion Rate (%)":
        c_y, t_y, y_t, lift_y = nov_df["ctrl_conv_pct"], nov_df["treat_conv_pct"], "Conversion (%)", nov_df["conv_rel_lift_pct"]
        t_stat = nt_map.get("night_conversion_rate", {})
        c_fmt, diff_col = "%{y:.2f}%", "conv_diff_pp"
    else:
        c_y, t_y, y_t, lift_y = nov_df["ctrl_cm_per_user_inr"], nov_df["treat_cm_per_user_inr"], "Night CM / User (₹)", None
        t_stat = nt_map.get("night_cm_per_customer_inr", {})
        c_fmt, diff_col = "₹%{y:.2f}", "cm_diff_per_user_inr"

    fig_nov.add_trace(
        go.Scatter(
            x=wk_labels, y=t_y, mode="lines+markers", name="Treatment (free_delivery)",
            line=dict(color=PALETTE["treatment"], width=3.0),
            marker=dict(size=8, line=dict(color="#FFFFFF", width=1.5)),
            hovertemplate=f"<b>free_delivery</b><br>%{{x}}<br>{y_t}: {c_fmt}<extra></extra>",
        )
    )
    fig_nov.add_trace(
        go.Scatter(
            x=wk_labels, y=c_y, mode="lines+markers", name="Control (₹25 fee)",
            line=dict(color=PALETTE["control"], width=2.4, dash="dash"),
            marker=dict(size=7, symbol="diamond", line=dict(color="#FFFFFF", width=1.2)),
            hovertemplate=f"<b>control</b><br>%{{x}}<br>{y_t}: {c_fmt}<extra></extra>",
        )
    )

    if nov_choice == "Night Orders / Assigned User":
        fig_nov.add_annotation(
            x=wk_labels[0], y=float(t_y.iloc[0]), text=f"W9 launch: +{lift_y.iloc[0]:.1f}% lift",
            showarrow=True, arrowhead=2, ax=28, ay=-32, font=dict(size=11, color=PALETTE["treatment"]),
            bgcolor="#EEF2FF", bordercolor=PALETTE["treatment"], borderpad=4,
        )
        fig_nov.add_annotation(
            x=wk_labels[-1], y=float(t_y.iloc[-1]), text=f"W16: {lift_y.iloc[-1]:+.2f}% (p=0.994 · No detectable difference)",
            showarrow=True, arrowhead=2, ax=-68, ay=-34, font=dict(size=10.5, color=PALETTE["neutral"]),
            bgcolor="#F1F5F9", bordercolor="#CBD5E1", borderpad=4,
        )

    style_fig(
        fig_nov,
        "Did the free-delivery effect persist across eight weeks?",
        f"Omnibus 7-df Group×Week Wald χ² = {t_stat.get('omnibus_7df_wald_chi2', 0):.2f} (p = {t_stat.get('omnibus_7df_wald_p', 0):.5f}) · Interaction slope = {t_stat.get('interaction_slope_diff', 0):+.5f}/wk (p = {t_stat.get('interaction_slope_p', 0):.5f})",
        height=390, y_title=y_t,
    )
    show_chart(fig_nov, key="p3_novelty_line")

    # Compact relative-lift decay bar strip
    fig_decay = go.Figure(
        go.Bar(
            x=wk_labels, y=nov_df["ord_rel_lift_pct"],
            marker=dict(color=[PALETTE["treatment"] if p < 0.05 else "#CBD5E1" for p in nov_df["ord_p_value"]], cornerradius=6),
            text=[f"{v:+.1f}%" for v in nov_df["ord_rel_lift_pct"]], textposition="outside",
            hovertemplate="<b>%{x}</b><br>Relative lift: %{y:+.2f}%<br>p-value: %{customdata:.4f}<extra></extra>",
            customdata=nov_df["ord_p_value"],
        )
    )
    fig_decay.add_hline(y=0, line_color=PALETTE["navy"], line_width=1.0)
    style_fig(fig_decay, "Weekly relative lift in night orders/user (Indigo = p < 0.05, Grey = not significant)", "Shows clean monotonic fade from W9 peak (+36.6%) to W16 convergence (−0.03%)", height=250, y_title="Relative Lift (%)")
    fig_decay.update_layout(showlegend=False, yaxis_range=[-6, float(nov_df["ord_rel_lift_pct"].max()) * 1.25])
    show_chart(fig_decay, key="p3_novelty_lift_bars")
    render_callout(
        "<b>Business Interpretation:</b> Free delivery initially increased night-order frequency, but the effect weakened over the post-launch period "
        "and was no longer detectable in the final week. The promotion also reduced contribution margin per assigned customer. "
        "The results do not support unrestricted free night delivery as a sustainable growth strategy."
    )
    render_insight("Control stayed flat (<i>p</i> = 0.120 · No significant difference) while treatment attenuated over time (<i>p</i> &lt; 10⁻¹⁰ · Statistically significant). This pattern is consistent with fading early response, though the experiment alone cannot prove the specific psychological cause.")

    # ------------------------------------------------------------------
    # Section D: Secondary Metrics Comparison (Forest / Effect Plot)
    # ------------------------------------------------------------------
    render_section(
        "Secondary Metrics Comparison (Holm-Bonferroni Adjusted)",
        "Distinguishes statistically significant effects (Holm p < 0.05) from null results. AOV & CM/order are conditional on placed orders.",
    )
    sec_df = exp_res[exp_res["family"] != "PRIMARY (Q12)"].copy()
    sec_df["sig_label"] = sec_df["p_value_holm"].apply(lambda p: "Significant (Holm p<0.05)" if p < 0.05 else "Not Significant")

    # Separate forest plots for intuitive units (no squashing % onto ₹!)
    f_l, f_r = st.columns(2)
    with f_l:
        sub_pct = sec_df[sec_df["family"].isin(["Conversion", "Order Frequency"])].copy()
        sub_pct["plot_val"] = sub_pct.apply(lambda r: r["abs_diff"] * 100 if r["unit"] == "proportion" else r["rel_lift_pct"], axis=1)
        sub_pct["disp_txt"] = sub_pct.apply(
            lambda r: f"{r['abs_diff']*100:+.2f} pp (Holm p={r['p_value_holm']:.2f})" if r["unit"] == "proportion" else f"{r['rel_lift_pct']:+.2f}% (Holm p={r['p_value_holm']:.3g})",
            axis=1,
        )
        fig_fp1 = go.Figure(
            go.Bar(
                y=sub_pct["label"], x=sub_pct["rel_lift_pct"], orientation="h",
                marker=dict(color=[PALETTE["positive"] if p < 0.05 else "#CBD5E1" for p in sub_pct["p_value_holm"]], cornerradius=5),
                text=sub_pct["disp_txt"], textposition="outside",
                hovertemplate="<b>%{y}</b><br>Rel Lift: %{x:+.2f}%<br>Ctrl: %{customdata[0]:.4f} | Treat: %{customdata[1]:.4f}<br>Holm p: %{customdata[2]:.4g}<extra></extra>",
                customdata=list(zip(sub_pct["control_value"], sub_pct["treat_value"], sub_pct["p_value_holm"])),
            )
        )
        fig_fp1.add_vline(x=0, line_color=PALETTE["navy"], line_width=1.2)
        style_fig(fig_fp1, "Conversion & Frequency Effects (% Lift)", "Grey bars = not statistically significant after Holm adjustment", height=290, x_title="Relative Effect (%)")
        fig_fp1.update_layout(showlegend=False, hovermode="y", xaxis_range=[-1, max(float(sub_pct["rel_lift_pct"].max()) * 1.9, 6)])
        show_chart(fig_fp1, key="p3_sec_conv_freq")

    with f_r:
        sub_cm = sec_df[sec_df["family"] == "Contribution Margin"].copy()
        fig_fp2 = go.Figure(
            go.Bar(
                y=sub_cm["label"], x=sub_cm["abs_diff"], orientation="h",
                error_x=dict(
                    type="data", symmetric=False,
                    array=(sub_cm["ci_95_high"] - sub_cm["abs_diff"]).tolist(),
                    arrayminus=(sub_cm["abs_diff"] - sub_cm["ci_95_low"]).tolist(),
                    color=PALETTE["navy"], thickness=1.5,
                ),
                marker=dict(color=[PALETTE["negative"] if (v < 0 and p < 0.05) else (PALETTE["positive"] if (v > 0 and p < 0.05) else "#CBD5E1") for v, p in zip(sub_cm["abs_diff"], sub_cm["p_value_holm"])], cornerradius=5),
                text=[f"{fmt_inr(v, 2, signed=True)}" for v in sub_cm["abs_diff"]], textposition="outside",
                hovertemplate="<b>%{y}</b><br>Diff: ₹%{x:+.2f}<br>95% CI: [₹%{customdata[0]:+.2f}, ₹%{customdata[1]:+.2f}]<br>Holm p: %{customdata[2]:.3e}<extra></extra>",
                customdata=list(zip(sub_cm["ci_95_low"], sub_cm["ci_95_high"], sub_cm["p_value_holm"])),
            )
        )
        fig_fp2.add_vline(x=0, line_color=PALETTE["navy"], line_width=1.2)
        style_fig(fig_fp2, "Contribution Margin Effects (₹ Diff + 95% CI)", "Every night CM metric worsens sharply under free delivery", height=290, x_title="Treatment − Control (₹)")
        fig_fp2.update_layout(showlegend=False, hovermode="y", xaxis_range=[float(sub_cm["ci_95_low"].min()) * 1.32, float(sub_cm["ci_95_high"].max()) * 1.35])
        show_chart(fig_fp2, key="p3_sec_cm")

    with st.expander("View Full Experiment Metrics Table (with Raw & Holm p-values)"):
        st.dataframe(exp_res, hide_index=True, width="stretch")
        render_download_csv(exp_res, "⬇ Download All Experiment Metrics (CSV)", "zippto_experiment_metrics.csv", "dl_p3_exp")

    # ------------------------------------------------------------------
    # Section E: Financial Trade-Off
    # ------------------------------------------------------------------
    render_section("The Financial Trade-Off", "Additional night orders do not automatically create additional business value.")
    if not group_totals.empty:
        gt = group_totals.set_index("experiment_group")
        extra_ord = int(gt.loc["free_delivery", "night_orders"] - gt.loc["control", "night_orders"])
        waived_fee = float(gt.loc["free_delivery", "implied_waived_night_fee_inr"])
        cm_pre_c = float(gt.loc["control", "night_cm_pre_store_inr"])
        cm_pre_t = float(gt.loc["free_delivery", "night_cm_pre_store_inr"])
        cm_post_c = float(gt.loc["control", "night_cm_inr"])
        cm_post_t = float(gt.loc["free_delivery", "night_cm_inr"])

        t1, t2, t3, t4 = st.columns(4)
        with t1:
            render_kpi_card("Extra Night Orders", f"+{fmt_int(extra_ord)}", sub="Treatment − Control (raw count)", badge="Temporary lift", badge_tone="acc")
        with t2:
            render_kpi_card("Waived Night Fees", fmt_inr_compact(waived_fee), sub=f"₹25 × {fmt_int(gt.loc['free_delivery', 'night_orders'])} orders", badge="Foregone revenue", badge_tone="neg", value_tone="neg")
        with t3:
            render_kpi_card("Total Night CM (Pre-Store)", fmt_inr_compact(cm_pre_t - cm_pre_c, signed=True), sub=f"T {fmt_inr_compact(cm_pre_t)} vs C {fmt_inr_compact(cm_pre_c)}", badge="Variable margin delta", badge_tone="neg", value_tone="neg")
        with t4:
            render_kpi_card("Total Night CM (Post-Store)", fmt_inr_compact(cm_post_t - cm_post_c, signed=True), sub=f"T {fmt_inr_compact(cm_post_t)} vs C {fmt_inr_compact(cm_post_c)}", badge="Includes shared fixed cost", badge_tone="neg", value_tone="neg")

        fig_tr = go.Figure()
        fig_tr.add_trace(go.Bar(name="Control (₹25 fee)", x=["Pre-Store Night CM", "Post-Store Night CM"], y=[cm_pre_c / 1e5, cm_post_c / 1e5], marker=dict(color=PALETTE["control"], cornerradius=6), text=[fmt_inr_compact(cm_pre_c, True), fmt_inr_compact(cm_post_c, True)], textposition="outside"))
        fig_tr.add_trace(go.Bar(name="Treatment (free_delivery)", x=["Pre-Store Night CM", "Post-Store Night CM"], y=[cm_pre_t / 1e5, cm_post_t / 1e5], marker=dict(color=PALETTE["treatment"], cornerradius=6), text=[fmt_inr_compact(cm_pre_t, True), fmt_inr_compact(cm_post_t, True)], textposition="outside"))
        fig_tr.add_hline(y=0, line_color=PALETTE["navy"], line_width=1.1)
        style_fig(fig_tr, "Did extra orders offset ₹3.94L in waived night delivery fees?", "8-week cumulative group-level night CM (₹ Lakhs)", height=310, y_title="₹ Lakhs")
        fig_tr.update_layout(barmode="group")
        show_chart(fig_tr, key="p3_fin_tradeoff")
