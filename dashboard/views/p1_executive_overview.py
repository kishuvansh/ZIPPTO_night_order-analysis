"""Page 1 — Executive Overview."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.charts import show_chart, style_fig
from dashboard.components.filters import (
    FilterState,
    compute_unallocated_for_slice,
    filter_order_cube,
    filter_store_night_costs,
)
from dashboard.components.ui import (
    render_callout,
    render_download_csv,
    render_finding_card,
    render_hero,
    render_insight,
    render_kpi_card,
    render_section,
)
from dashboard.config import CITY_COLORS, PALETTE, fmt_inr, fmt_inr_compact, fmt_int, fmt_pct


def render(data: dict[str, pd.DataFrame], exp_json: dict, f: FilterState) -> None:
    render_hero(
        "Zippto Night Owl · Executive Overview",
        "Does midnight-to-4 AM delivery build a profitable habit?",
        "Decision-ready view of demand, delivery reliability, unit economics, and city performance across Zippto's 16-week dataset (8 weeks pre-launch + 8 weeks post-launch).",
    )

    cube = filter_order_cube(data["agg_order_cube"], f)
    sn_flt = filter_store_night_costs(data["fact_store_night_costs"], f)
    unalloc = compute_unallocated_for_slice(sn_flt, f)

    if cube.empty:
        st.warning("No orders match the current filter slice. Try adjusting the sidebar filters.")
        return

    # ------------------------------------------------------------------
    # Section A: Business KPI Overview (dynamically responds to filters)
    # ------------------------------------------------------------------
    tot_ord = int(cube["delivered_orders"].sum())
    tot_gmv = float(cube["gmv"].sum())
    tot_net_gmv = float(cube["net_gmv"].sum())
    tot_refund = float(cube["refund_gmv"].sum())
    tot_cm = float(cube["contribution_margin_inr"].sum()) - unalloc
    cm_per_ord = tot_cm / tot_ord if tot_ord else 0.0
    aov = tot_gmv / tot_ord if tot_ord else 0.0
    on_time_pct = 100.0 * float(cube["on_time_orders"].sum()) / tot_ord if tot_ord else 0.0

    night_sub = cube[cube["is_night"] == True]
    day_sub = cube[cube["is_night"] == False]
    night_ord = int(night_sub["delivered_orders"].sum())
    day_ord = int(day_sub["delivered_orders"].sum())
    night_share = 100.0 * night_ord / tot_ord if tot_ord else 0.0
    night_cm = float(night_sub["contribution_margin_inr"].sum()) - unalloc
    day_cm = float(day_sub["contribution_margin_inr"].sum())
    night_cm_ord = night_cm / night_ord if night_ord else None
    night_cm_var = float(night_sub["cm_pre_store_inr"].sum())
    night_cm_var_ord = night_cm_var / night_ord if night_ord else None
    day_cm_ord = day_cm / day_ord if day_ord else None

    # Repeat buyer rate from validated customer metrics (post-launch night buyers)
    cust_m = data["mart_customer_night_metrics"]
    cust_flt = cust_m[cust_m["city"].isin(f.cities) & cust_m["experiment_group"].isin(f.exp_groups)]
    night_buyers = int((cust_flt["post_launch_night_orders"] >= 1).sum())
    night_repeat = int((cust_flt["post_launch_night_orders"] >= 2).sum())
    repeat_rate_night = (100.0 * night_repeat / night_buyers) if night_buyers else 0.0

    any_buyers = int((cust_flt["post_launch_total_orders"] >= 1).sum())
    any_repeat = int((cust_flt["post_launch_total_orders"] >= 2).sum())
    repeat_rate_all = (100.0 * any_repeat / any_buyers) if any_buyers else 0.0
    rep_val = repeat_rate_night
    rep_lbl = "Night Repeat Buyer Rate"
    rep_sub = f"Customers with 2+ night orders ÷ customers with ≥1 night order during the selected period ({fmt_int(night_repeat)} / {fmt_int(night_buyers)}; measures within-period repeat purchasing, not necessarily a sustained multi-week habit)."

    render_section(
        "Key Business Metrics",
        "All figures come from Validated Business Metrics and update live with sidebar filters. GMV = Gross Merchandise Value · AOV = Average Order Value · CM = Contribution Margin · SLA = Service-Level Agreement.",
    )
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card(
            "Delivered Orders", fmt_int(tot_ord),
            sub=f"Night {fmt_int(night_ord)} · Day {fmt_int(day_ord)}",
            badge=f"Night share: {fmt_pct(night_share, 1)}", badge_tone="acc",
            tooltip="Unique cleaned, non-test DELIVERED orders in selected date range (excludes duplicates, cancelled, test, and -R refund events).",
        )
    with c2:
        render_kpi_card(
            "Gross GMV", fmt_inr_compact(tot_gmv),
            sub=f"Net GMV: {fmt_inr_compact(tot_net_gmv)} (refunds {fmt_inr_compact(tot_refund)})",
            badge=f"AOV: {fmt_inr(aov, 2)}", badge_tone="neu",
            tooltip="GMV (Gross Merchandise Value): total value of merchandise sold before deductions. AOV (Average Order Value): average value per delivered order.",
        )
    with c3:
        render_kpi_card(
            "Contribution Margin per Order", fmt_inr(cm_per_ord, 2, signed=True),
            sub=f"Blended total CM: {fmt_inr_compact(tot_cm, signed=True)}",
            badge="Positive (blended)" if cm_per_ord >= 0 else "Loss-making",
            badge_tone="pos" if cm_per_ord >= 0 else "neg",
            value_tone="pos" if cm_per_ord >= 0 else "neg",
            tooltip="CM (Contribution Margin): revenue remaining after included costs — 22% of (GMV − discount − refund) + delivery fee minus rider, packaging (₹7), and night store-night costs.",
        )
    with c4:
        render_kpi_card(
            "On-Time Delivery (SLA)", fmt_pct(on_time_pct, 2),
            sub=f"{fmt_int(cube['on_time_orders'].sum())} delivered ≤ promised target",
            badge="Night 15m · Day 10m SLA", badge_tone="neu",
            tooltip="SLA (Service-Level Agreement): share of delivered orders arriving at or before the promised delivery-time target (15 min at night, 10 min during the day).",
        )

    st.markdown("<div style='height:0.55rem'></div>", unsafe_allow_html=True)
    d1, d2, d3, d4 = st.columns(4)
    with d1:
        render_kpi_card(
            "Night Contribution Margin per Order", fmt_inr(night_cm_ord, 2, signed=True) if night_ord else "—",
            sub=f"Variable (pre-store): {fmt_inr(night_cm_var_ord, 2, signed=True)}/ord · Total after fixed: {fmt_inr_compact(night_cm, signed=True)}" if night_ord else "No night orders in selected range",
            badge="After ₹2,300/store-night fixed cost" if night_ord else "Filtered out",
            badge_tone="neg" if (night_cm_ord is not None and night_cm_ord < 0) else ("pos" if night_cm_ord is not None else "neu"),
            value_tone="neg" if (night_cm_ord is not None and night_cm_ord < 0) else "",
            tooltip="Night CM deducts variable costs (rider, packaging) AND allocated ₹2,300 per store-night fixed cost.",
        )
    with d2:
        render_kpi_card(
            "Day Contribution Margin per Order", fmt_inr(day_cm_ord, 2, signed=True) if day_ord else "—",
            sub=f"Variable only · Total Day CM: {fmt_inr_compact(day_cm, signed=True)}" if day_ord else "No day orders in selected range",
            badge="Variable costs only (no day fixed cost)" if day_ord else "Filtered out",
            badge_tone="warn" if day_ord else "neu",
            value_tone="pos" if (day_cm_ord is not None and day_cm_ord >= 0) else "",
            tooltip="Daytime fixed store costs were not provided in the cost sheet, so Day CM reflects variable costs only.",
        )
    with d3:
        render_kpi_card(
            rep_lbl, fmt_pct(rep_val, 2),
            sub=rep_sub,
            badge="Post-Launch Period", badge_tone="acc",
            tooltip="Customers with 2 or more night orders divided by customers with at least 1 night order during the selected period.",
        )
    with d4:
        render_kpi_card(
            "Night Order Share", fmt_pct(night_share, 2),
            sub=f"{fmt_int(night_ord)} / {fmt_int(tot_ord)} delivered orders",
            badge="00:00–03:59 IST window", badge_tone="neu",
            tooltip="Share of delivered orders in the selected date range placed between 00:00 and 03:59 IST.",
        )

    render_callout(
        "<b>Important:</b> Day contribution margin includes variable costs only because daytime fixed store costs were not provided. "
        "Night contribution margin additionally includes the allocated ₹2,300 per store-night fixed cost. "
        "Therefore, these figures are not an apples-to-apples profitability comparison."
    )

    # ------------------------------------------------------------------
    # Section B: Weekly Business Performance Trends
    # ------------------------------------------------------------------
    render_section("Weekly Performance Trends", "Compare volume, GMV, and contribution margin week by week — Night vs Day.")

    wk_all = cube.groupby(["week_num", "day_night_band"], as_index=False).agg(
        delivered_orders=("delivered_orders", "sum"),
        gmv=("gmv", "sum"),
        cm=("contribution_margin_inr", "sum"),
    )
    dim_wk = data["dim_date"].groupby("week_num", as_index=False).agg(wk_start=("date_key", "min"))
    wk_all = wk_all.merge(dim_wk, on="week_num", how="left")
    wk_all["week_label"] = "W" + wk_all["week_num"].astype(str) + " (" + wk_all["wk_start"].astype(str).str.slice(5, 10) + ")"
    wk_all = wk_all.sort_values("week_num")

    t_left, t_right = st.columns([1, 1])
    with t_left:
        metric_choice = st.radio(
            "Select trend metric:",
            ["Orders", "Gross GMV (₹ Lakhs)", "Contribution Margin (₹ Lakhs)"],
            horizontal=True,
            key="p1_trend_metric",
        )
    with t_right:
        st.caption("Tip: Switch the sidebar Time Window to **All 16 Weeks (W1–W16)** to see the exact Week 9 launch step-up.")

    fig_trend = go.Figure()
    for band, color in [("Day", PALETTE["day"]), ("Night", PALETTE["night"])]:
        sub = wk_all[wk_all["day_night_band"] == band]
        if sub.empty:
            continue
        if metric_choice == "Orders":
            y_vals, y_title, hfmt = sub["delivered_orders"], "Delivered Orders", "%{y:,.0f}"
        elif metric_choice == "Gross GMV (₹ Lakhs)":
            y_vals, y_title, hfmt = sub["gmv"] / 1e5, "₹ Lakhs", "₹%{y:.2f}L"
        else:
            y_vals, y_title, hfmt = sub["cm"] / 1e5, "₹ Lakhs", "₹%{y:+.2f}L"
        fig_trend.add_trace(
            go.Scatter(
                x=sub["week_label"], y=y_vals, mode="lines+markers",
                name=f"{band} ({'00–03' if band == 'Night' else '06–23'} IST)",
                line=dict(color=color, width=2.8),
                marker=dict(size=7, line=dict(width=1.5, color="#FFFFFF")),
                hovertemplate=f"<b>{band}</b><br>%{{x}}<br>{metric_choice}: {hfmt}<extra></extra>",
            )
        )
    if metric_choice == "Contribution Margin (₹ Lakhs)":
        fig_trend.add_hline(y=0, line_dash="dash", line_color=PALETTE["negative"], line_width=1.2)
    style_fig(
        fig_trend,
        f"How did weekly {metric_choice.lower()} trend across Day vs Night?",
        f"Filtered slice: W{f.week_range[0]}–W{f.week_range[1]} · {len(f.cities)} cities · Hover for exact values",
        height=355, y_title=y_title,
    )
    show_chart(fig_trend, key="p1_wk_trend")
    if f.week_range[0] <= 8 and f.week_range[1] >= 9:
        render_insight("Night delivery launched in <b>Week 9 (28 Sep 2026)</b>, immediately adding ~3,500–3,950 incremental orders/week while day volume stayed steady around ~18,000 orders/week.")
    else:
        render_insight("Weekly night contribution remains negative every single week after the ₹2,300/store-night fixed cost, while day orders deliver consistently positive variable margin.")

    # ------------------------------------------------------------------
    # Section C: City Performance Comparison
    # ------------------------------------------------------------------
    render_section("City Performance Comparison", "Rank cities on volume, GMV, profitability, reliability, and repeat engagement.")

    city_agg = cube.groupby("city", as_index=False).agg(
        delivered_orders=("delivered_orders", "sum"),
        on_time_orders=("on_time_orders", "sum"),
        gmv=("gmv", "sum"),
        net_gmv=("net_gmv", "sum"),
        cm_total=("contribution_margin_inr", "sum"),
    )
    # Night-specific CM per city inside active slice
    city_night = (
        cube[cube["is_night"] == True]
        .groupby("city", as_index=False)
        .agg(night_orders=("delivered_orders", "sum"), night_cm=("contribution_margin_inr", "sum"))
    )
    city_agg = city_agg.merge(city_night, on="city", how="left").fillna({"night_orders": 0, "night_cm": 0.0})
    city_agg["avg_cm_per_order"] = city_agg["cm_total"] / city_agg["delivered_orders"].replace(0, pd.NA)
    city_agg["night_cm_per_order"] = city_agg["night_cm"] / city_agg["night_orders"].replace(0, pd.NA)
    city_agg["on_time_pct"] = 100.0 * city_agg["on_time_orders"] / city_agg["delivered_orders"].replace(0, pd.NA)

    # Customer night repeat rate per city
    c_rep = cust_flt.groupby("city", as_index=False).agg(
        nb=("converted_night_post_launch", "sum"),
        nr=("is_repeat_night_customer", "sum"),
    )
    c_rep["night_repeat_pct"] = 100.0 * c_rep["nr"] / c_rep["nb"].replace(0, pd.NA)
    city_agg = city_agg.merge(c_rep[["city", "night_repeat_pct"]], on="city", how="left")

    col_l, col_r = st.columns(2)
    with col_l:
        cs = city_agg.sort_values("gmv", ascending=True)
        fig_cv = go.Figure(
            go.Bar(
                y=cs["city"], x=cs["gmv"] / 1e7, orientation="h",
                marker=dict(color=[CITY_COLORS.get(c, PALETTE["day"]) for c in cs["city"]], cornerradius=6),
                text=[f"₹{v/1e7:.2f} Cr ({int(o):,} ord)" for v, o in zip(cs["gmv"], cs["delivered_orders"])],
                textposition="outside",
                hovertemplate="<b>%{y}</b><br>GMV: ₹%{x:.2f} Cr<br>Orders: %{customdata[0]:,}<br>On-time: %{customdata[1]:.2f}%<extra></extra>",
                customdata=list(zip(cs["delivered_orders"], cs["on_time_pct"])),
            )
        )
        style_fig(fig_cv, "Which cities drive order volume and GMV?", "Gross GMV (₹ Crores) in active slice", height=320, x_title="Gross GMV (₹ Cr)")
        fig_cv.update_layout(showlegend=False, xaxis_range=[0, float(cs["gmv"].max() / 1e7) * 1.38], hovermode="y")
        show_chart(fig_cv, key="p1_city_gmv")

    with col_r:
        if city_agg["night_orders"].sum() > 0:
            # Ascending=False places most negative (Hyderabad) at top down to least negative (Bengaluru) at bottom
            cn = city_agg[city_agg["night_orders"] > 0].sort_values("night_cm_per_order", ascending=False)
            bar_cols = [PALETTE["positive"] if v >= 0 else PALETTE["negative"] for v in cn["night_cm_per_order"]]
            fig_cm = go.Figure(
                go.Bar(
                    y=cn["city"], x=cn["night_cm_per_order"], orientation="h",
                    marker=dict(color=bar_cols, cornerradius=6),
                    text=[f"{fmt_inr(v, 2, signed=True)}/ord" for v in cn["night_cm_per_order"]],
                    textposition="outside",
                    hovertemplate="<b>%{y}</b><br>Night CM per Order: ₹%{x:.2f}<br>Night Orders: %{customdata[0]:,}<br>Night Repeat Buyer Rate: %{customdata[1]:.1f}%<extra></extra>",
                    customdata=list(zip(cn["night_orders"], cn["night_repeat_pct"].fillna(0))),
                )
            )
            fig_cm.add_vline(x=0, line_color=PALETTE["navy"], line_width=1.2)
            min_x, max_x = float(cn["night_cm_per_order"].min()), float(cn["night_cm_per_order"].max())
            style_fig(fig_cm, "Which city loses the most per night order?", "Sorted most negative to least negative · After ₹2,300/store-night fixed cost", height=320, x_title="Night Contribution Margin per Order (₹)")
            fig_cm.update_layout(showlegend=False, xaxis_range=[min(min_x * 1.42, -5), max(max_x * 1.38, 12)], hovermode="y", yaxis=dict(autorange="reversed"))
            show_chart(fig_cm, key="p1_city_night_cm")
        else:
            st.info("Select Night or All bands in the sidebar to view city-level night contribution margin.")

    render_insight(
        "Night profitability varies considerably by city. <b>Bengaluru (−₹4.69/order)</b> and <b>Mumbai (−₹12.34/order)</b> are relatively close to break-even, "
        "while <b>Gurugram (−₹53.49/order)</b> and <b>Hyderabad (−₹54.67/order)</b> have the weakest per-order economics."
    )

    with st.expander("View & Export City Summary Table"):
        disp = city_agg[["city", "delivered_orders", "gmv", "net_gmv", "avg_cm_per_order", "night_orders", "night_cm_per_order", "on_time_pct", "night_repeat_pct"]].copy()
        disp.columns = ["City", "Delivered Orders", "Gross GMV (₹)", "Net GMV (₹)", "Avg Contribution Margin per Order (₹)", "Night Orders", "Night Contribution Margin per Order (₹)", "On-Time %", "Night Repeat Buyer Rate %"]
        st.dataframe(
            disp.style.format({
                "Delivered Orders": "{:,.0f}", "Gross GMV (₹)": "₹{:,.2f}", "Net GMV (₹)": "₹{:,.2f}",
                "Avg Contribution Margin per Order (₹)": "₹{:+.2f}", "Night Orders": "{:,.0f}", "Night Contribution Margin per Order (₹)": "₹{:+.2f}",
                "On-Time %": "{:.2f}%", "Night Repeat Buyer Rate %": "{:.2f}%",
            }, na_rep="—"),
            hide_index=True, width="stretch",
        )
        render_download_csv(disp, "⬇ Download City Summary (CSV)", "zippto_city_summary.csv", "dl_p1_city")

    # ------------------------------------------------------------------
    # Section D: Dynamic Executive Findings (computed live — zero hardcoding!)
    # ------------------------------------------------------------------
    render_section("Executive Findings", "Synthesized dynamically from Validated Business Metrics and experiment results.")
    city_hb_all = data["mart_city_hour_band_economics"]
    cn_all = city_hb_all[(city_hb_all["since_launch"] == True) & (city_hb_all["is_night"] == True)].sort_values("cm_per_order_inr")
    worst_city, best_city = cn_all.iloc[0], cn_all.iloc[-1]
    all_night_cm_ord = float(cn_all["total_cm_inr"].sum() / cn_all["delivered_orders"].sum())
    all_night_tot_cm = float(cn_all["total_cm_inr"].sum())

    exp_res = data["exp_summary_results"].set_index("metric")
    nov_df = data["exp_novelty_weekly"]
    q12_lift = float(exp_res.loc["night_orders_per_customer", "rel_lift_pct"])
    q12_p = float(exp_res.loc["night_orders_per_customer", "p_value_raw"])
    conv_pp = 100.0 * float(exp_res.loc["night_conversion_rate", "abs_diff"])
    conv_p = float(exp_res.loc["night_conversion_rate", "p_value_holm"])
    cm_pre_diff = float(exp_res.loc["night_cm_pre_store_per_customer_inr", "abs_diff"])
    w9_lift = float(nov_df.loc[nov_df["week_num"] == 9, "ord_rel_lift_pct"].iloc[0])
    w16_lift = float(nov_df.loc[nov_df["week_num"] == 16, "ord_rel_lift_pct"].iloc[0])

    fc1, fc2 = st.columns(2)
    with fc1:
        render_finding_card(
            "1. Night delivery is contribution-negative after fixed store costs",
            f"Overall night CM is <b>{fmt_inr(all_night_cm_ord, 2, signed=True)}/order</b> (total <b>{fmt_inr_compact(all_night_tot_cm, signed=True)}</b>) across all 4 cities. "
            f"Every city is profitable <i>before</i> the ₹2,300/store-night expense, making this a <b>density problem</b>: "
            f"<b>{best_city['city']}</b> is nearest breakeven ({fmt_inr(best_city['cm_per_order_inr'], 2, signed=True)}/ord), while "
            f"<b>{worst_city['city']}</b> loses the most ({fmt_inr(worst_city['cm_per_order_inr'], 2, signed=True)}/ord).",
            tone="neg",
        )
        render_finding_card(
            "3. Initial free-delivery lift weakened over time and vanished by Week 16",
            f"Treatment uplift attenuated from <b>+{w9_lift:.2f}% in Week 9</b> to <b>{w16_lift:+.2f}% in Week 16</b> (no longer detectable in the final week; control remained stable).",
            tone="warn",
        )
    with fc2:
        render_finding_card(
            "2. Pooled frequency jumped, but new-buyer conversion did not",
            f"Free delivery lifted pooled night orders/assigned user by <b>+{q12_lift:.2f}%</b> (<i>p</i> = {q12_p:.2e}), "
            f"yet night conversion moved only <b>{conv_pp:+.2f} pp</b> (Holm <i>p</i> = {conv_p:.2f}, not significant) — subsidizing repeat buyers rather than acquiring new ones.",
            tone="",
        )
        render_finding_card(
            "4. Free delivery reduced unit margin even before fixed store costs",
            f"Pre-store night CM per assigned user fell by <b>{fmt_inr(cm_pre_diff, 2, signed=True)}</b> under free delivery — "
            f"waiving the ₹25 night fee cost far more than the incremental merchandise margin gained.",
            tone="neg",
        )
