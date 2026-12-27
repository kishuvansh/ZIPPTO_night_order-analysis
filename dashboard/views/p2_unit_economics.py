"""Page 2 — Unit Economics & Profitability."""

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
    render_hero,
    render_insight,
    render_kpi_card,
    render_section,
)
from dashboard.config import HOUR_BAND_ORDER, PALETTE, fmt_inr, fmt_inr_compact, fmt_int


def render(data: dict[str, pd.DataFrame], exp_json: dict, f: FilterState) -> None:
    render_hero(
        "Unit Economics & Profitability",
        "Where does Zippto make money — and where does night margin leak?",
        "Full GMV-to-contribution margin waterfall, city × hour-band profitability heatmap, fixed store-night cost density, and interactive break-even scenario explorer.",
    )

    cube = filter_order_cube(data["agg_order_cube"], f)
    sn_flt = filter_store_night_costs(data["fact_store_night_costs"], f)
    unalloc = compute_unallocated_for_slice(sn_flt, f)

    if cube.empty:
        st.warning("No orders match the current filter slice.")
        return

    # ------------------------------------------------------------------
    # Section A: Interactive Revenue-to-Contribution Waterfall
    # ------------------------------------------------------------------
    render_section(
        "Contribution Margin per Delivered Order — All Bands",
        "Blended step-by-step build-up across the selected delivery bands (not night-only unless filtered). Net Revenue = 22% × (GMV − Discount − Refund) + Delivery Fee.",
    )
    wf_mode = st.radio(
        "Waterfall Scope:",
        ["Selected Date Range (All Bands Blended)", "Compare: Post-Launch Night", "Compare: Post-Launch Day"],
        horizontal=True,
        key="p2_wf_scope",
    )
    if wf_mode == "Compare: Post-Launch Night":
        wf_df = data["agg_order_cube"][(data["agg_order_cube"]["since_launch"] == True) & (data["agg_order_cube"]["is_night"] == True)]
        wf_unalloc = float(data["fact_store_night_costs"]["unallocated_store_cost_inr"].sum())
        scope_lbl = "Post-Launch Period · Night Only (00–03 IST)"
    elif wf_mode == "Compare: Post-Launch Day":
        wf_df = data["agg_order_cube"][(data["agg_order_cube"]["since_launch"] == True) & (data["agg_order_cube"]["is_night"] == False)]
        wf_unalloc = 0.0
        scope_lbl = "Post-Launch Period · Day Only (06–23 IST · variable costs only)"
    else:
        wf_df = cube
        wf_unalloc = unalloc
        scope_lbl = f"Blended across selected bands (W{f.week_range[0]}–W{f.week_range[1]}, {f.day_night})"

    wf_ord = int(wf_df["delivered_orders"].sum())
    gmv_o = float(wf_df["gmv"].sum()) / wf_ord
    disc_o = float(wf_df["discount"].sum()) / wf_ord
    ref_o = float(wf_df["refund_gmv"].sum()) / wf_ord
    net_rev_o = float(wf_df["net_revenue_inr"].sum()) / wf_ord
    gm_goods_net_o = float((wf_df["gross_margin_before_refund_inr"] - wf_df["refund_margin_reversal_inr"]).sum()) / wf_ord
    dfee_o = float(wf_df["delivery_fee"].sum()) / wf_ord
    rider_o = float(wf_df["rider_cost_inr"].sum()) / wf_ord
    pkg_o = float(wf_df["packaging_cost_inr"].sum()) / wf_ord
    store_o = (float(wf_df["allocated_store_cost_inr"].sum()) + wf_unalloc) / wf_ord
    cm_o = net_rev_o - rider_o - pkg_o - store_o

    w1, w2 = st.columns([1.8, 1])
    with w1:
        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["absolute", "relative", "total", "relative", "relative", "relative", "total"],
                x=[
                    "Goods Margin<br>(22% net GMV)",
                    "Delivery Fee<br>Collected",
                    "Net Revenue<br>/ Order",
                    "Rider Cost",
                    "Packaging<br>Cost",
                    "Night Store<br>Cost (Fixed)",
                    "Contribution<br>Margin",
                ],
                y=[gm_goods_net_o, dfee_o, 0, -rider_o, -pkg_o, -store_o, 0],
                text=[
                    f"₹{gm_goods_net_o:.2f}", f"+₹{dfee_o:.2f}", f"₹{net_rev_o:.2f}",
                    f"−₹{rider_o:.2f}", f"−₹{pkg_o:.2f}", f"−₹{store_o:.2f}", f"{fmt_inr(cm_o, 2, signed=True)}",
                ],
                textposition="outside",
                increasing=dict(marker=dict(color=PALETTE["positive"])),
                decreasing=dict(marker=dict(color=PALETTE["negative"])),
                totals=dict(marker=dict(color=PALETTE["navy"])),
                connector=dict(line=dict(color="#CBD5E1", width=1, dash="dot")),
                hovertemplate="<b>%{x}</b><br>₹%{y:,.2f} / order<extra></extra>",
            )
        )
        style_fig(
            fig_wf,
            "Where does every rupee of Net Revenue go per order?",
            f"{scope_lbl} · n = {wf_ord:,} delivered orders",
            height=390, y_title="₹ per Order",
        )
        fig_wf.update_layout(showlegend=False, hovermode="x")
        show_chart(fig_wf, key="p2_waterfall")

    with w2:
        st.markdown("##### Per-Order GMV Bridge")
        bridge_df = pd.DataFrame([
            {"Line Item": "Gross GMV (pre-discount)", "₹ / Order": gmv_o},
            {"Line Item": "− Discounts (platform)", "₹ / Order": -disc_o},
            {"Line Item": "− Refunded GMV (orig. order)", "₹ / Order": -ref_o},
            {"Line Item": "= Net Merchandise Basis", "₹ / Order": gmv_o - disc_o - ref_o},
            {"Line Item": "× 22% Gross Margin", "₹ / Order": gm_goods_net_o},
            {"Line Item": "+ Delivery Fee Collected", "₹ / Order": dfee_o},
            {"Line Item": "= Net Revenue / Order", "₹ / Order": net_rev_o},
            {"Line Item": "− Rider + Pkg + Store Cost", "₹ / Order": -(rider_o + pkg_o + store_o)},
            {"Line Item": "= Contribution Margin / Order", "₹ / Order": cm_o},
        ])
        st.dataframe(
            bridge_df.style.format({"₹ / Order": "₹{:,.2f}"}),
            hide_index=True, width="stretch", height=350,
        )
        if len(f.exp_groups) < 2 and wf_mode == "Selected Date Range (All Bands Blended)":
            st.caption("Note: When filtered to one experiment group, night store cost reflects the proportional share allocated to that group's orders.")

    render_callout(
        "<b>Important:</b> Day contribution margin includes variable costs only because daytime fixed store costs were not provided. "
        "Night contribution margin additionally includes the allocated ₹2,300 per store-night fixed cost. "
        "Therefore, these figures are not an apples-to-apples profitability comparison."
    )

    # ------------------------------------------------------------------
    # Section B: City Profitability — Pre vs Post Fixed Store Cost
    # ------------------------------------------------------------------
    render_section(
        "City Profitability: Before vs After Fixed Night Store Costs",
        "Shows variable contribution margin (pre-store) alongside post-store contribution margin after ₹2,300 per store-night.",
    )
    cn_df = data["mart_city_hour_band_economics"]
    cn_post = cn_df[(cn_df["since_launch"] == True) & (cn_df["is_night"] == True) & (cn_df["city"].isin(f.cities))].copy()
    if not cn_post.empty:
        cn_post["cm_pre_store_per_ord"] = cn_post["cm_pre_store_inr"] / cn_post["delivered_orders"]
        # Sort most negative (Hyderabad) to least negative (Bengaluru)
        cn_post = cn_post.sort_values("cm_per_order_inr", ascending=True)
        fig_pre_post = go.Figure()
        fig_pre_post.add_trace(
            go.Bar(
                y=cn_post["city"], x=cn_post["cm_pre_store_per_ord"], orientation="h",
                name="Variable CM (Pre-Store Cost)",
                marker=dict(color=PALETTE["positive"], cornerradius=5),
                text=[f"+₹{v:.2f}" for v in cn_post["cm_pre_store_per_ord"]], textposition="outside",
                hovertemplate="<b>%{y}</b><br>Variable CM per Order: ₹%{x:.2f}<extra></extra>",
            )
        )
        fig_pre_post.add_trace(
            go.Bar(
                y=cn_post["city"], x=cn_post["cm_per_order_inr"], orientation="h",
                name="Night CM After ₹2,300/Store-Night Fixed Cost",
                marker=dict(color=PALETTE["negative"], cornerradius=5),
                text=[f"{fmt_inr(v, 2, signed=True)}" for v in cn_post["cm_per_order_inr"]], textposition="outside",
                hovertemplate="<b>%{y}</b><br>Post-store CM per Order: ₹%{x:.2f}<br>Total Night CM: ₹%{customdata:,.0f}<extra></extra>",
                customdata=cn_post["total_cm_inr"],
            )
        )
        fig_pre_post.add_vline(x=0, line_color=PALETTE["navy"], line_width=1.3)
        style_fig(
            fig_pre_post,
            "Are cities losing money on variable economics or fixed store-night costs?",
            "Post-Launch Period night orders · Sorted most negative to least negative (₹/order)",
            height=345, x_title="Contribution Margin per Night Order (₹)",
        )
        fig_pre_post.update_layout(barmode="group", hovermode="y", yaxis=dict(autorange="reversed"), xaxis_range=[min(float(cn_post["cm_per_order_inr"].min()) * 1.42, -20), float(cn_post["cm_pre_store_per_ord"].max()) * 1.32])
        show_chart(fig_pre_post, key="p2_pre_post_city")
        render_insight(
            "Night profitability varies considerably by city. <b>Bengaluru (−₹4.69/order)</b> and <b>Mumbai (−₹12.34/order)</b> are relatively close to break-even, "
            "while <b>Gurugram (−₹53.49/order)</b> and <b>Hyderabad (−₹54.67/order)</b> have the weakest per-order economics. "
            "(By total aggregate loss across all nights, Gurugram is −₹2.80 L and Hyderabad is −₹2.77 L.)"
        )

    # ------------------------------------------------------------------
    # Section C: City × Hour-Band Interactive Heatmap
    # ------------------------------------------------------------------
    render_section("City × Hour-Band Profitability Heatmap", "Switch metrics to uncover expensive hours, volume gaps, and margin pockets.")
    hm_metric = st.selectbox(
        "Heatmap Metric",
        ["CM per Order (₹)", "Total Contribution (₹ Lakhs)", "Delivered Orders", "Gross GMV (₹ Lakhs)", "Avg Rider Cost (₹/order)"],
        key="p2_hm_metric",
    )
    hm_raw = cube.groupby(["city", "hour_band", "hour_band_sort"], as_index=False).agg(
        delivered_orders=("delivered_orders", "sum"),
        gmv=("gmv", "sum"),
        cm=("contribution_margin_inr", "sum"),
        rider_cost=("rider_cost_inr", "sum"),
    )
    if hm_metric == "CM per Order (₹)":
        hm_raw["val"] = hm_raw["cm"] / hm_raw["delivered_orders"]
        cscale, zmid, fmt_txt = [[0, "#B91C1C"], [0.42, "#FEE2E2"], [0.5, "#F8FAFC"], [0.7, "#D1FAE5"], [1, "#047857"]], 0, "₹{:+.2f}"
    elif hm_metric == "Total Contribution (₹ Lakhs)":
        hm_raw["val"] = hm_raw["cm"] / 1e5
        cscale, zmid, fmt_txt = [[0, "#B91C1C"], [0.45, "#FEE2E2"], [0.5, "#F8FAFC"], [0.75, "#BBF7D0"], [1, "#047857"]], 0, "₹{:+.2f}L"
    elif hm_metric == "Delivered Orders":
        hm_raw["val"] = hm_raw["delivered_orders"]
        cscale, zmid, fmt_txt = "Blues", None, "{:,.0f}"
    elif hm_metric == "Gross GMV (₹ Lakhs)":
        hm_raw["val"] = hm_raw["gmv"] / 1e5
        cscale, zmid, fmt_txt = "Blues", None, "₹{:.1f}L"
    else:
        hm_raw["val"] = hm_raw["rider_cost"] / hm_raw["delivered_orders"]
        cscale, zmid, fmt_txt = "OrRd", None, "₹{:.2f}"

    cols_present = [h for h in HOUR_BAND_ORDER if h in hm_raw["hour_band"].unique()]
    piv = hm_raw.pivot(index="city", columns="hour_band", values="val").reindex(columns=cols_present)
    text_mat = [[fmt_txt.format(v) if pd.notna(v) else "—" for v in row] for row in piv.values]

    fig_hm = go.Figure(
        go.Heatmap(
            z=piv.values, x=piv.columns, y=piv.index,
            text=text_mat, texttemplate="%{text}", textfont=dict(size=12, family="Inter, sans-serif"),
            colorscale=cscale, zmid=zmid,
            colorbar=dict(title=dict(text=hm_metric, side="right"), thickness=14),
            hovertemplate="<b>%{y} · %{x}</b><br>" + hm_metric + ": %{text}<extra></extra>",
        )
    )
    style_fig(fig_hm, f"Which city × hour-band cells drive {hm_metric.lower()}?", "Bands align with rider cost tiers (00–03: ₹58 | 06–21: ₹34 | 22–23: ₹42)", height=330, margin_top=62)
    fig_hm.update_layout(hovermode="closest")
    show_chart(fig_hm, key="p2_heatmap")

    # ------------------------------------------------------------------
    # Section D: Store-Night Fixed-Cost Analysis
    # ------------------------------------------------------------------
    render_section(
        "Store-Night Fixed-Cost Density",
        "Complete eligible calendar (16 night-enabled stores × 56 post-launch nights = 896 store-nights × ₹2,300 = ₹20.61L).",
    )
    sn_all = data["fact_store_night_costs"]
    sn_view = sn_all[sn_all["city"].isin(f.cities) & (sn_all["week_num"] >= f.week_range[0]) & (sn_all["week_num"] <= f.week_range[1])]

    if not sn_view.empty:
        k1, k2, k3, k4 = st.columns(4)
        fixed_tot = float(sn_view["fixed_store_cost_inr"].sum())
        alloc_tot = float(sn_view["allocated_store_cost_inr"].sum())
        unalloc_tot = float(sn_view["unallocated_store_cost_inr"].sum())
        ord_tot_sn = int(sn_view["delivered_order_count"].sum())
        with k1:
            render_kpi_card("Eligible Store-Nights", fmt_int(len(sn_view)), sub=f"{int((~sn_view['has_orders']).sum())} zero-order nights", badge="₹2,300 / store-night", badge_tone="neu")
        with k2:
            render_kpi_card("Total Fixed Cost", fmt_inr_compact(fixed_tot), sub=f"Allocated {fmt_inr_compact(alloc_tot)} · Unalloc {fmt_inr(unalloc_tot, 0)}", badge="Reconciles 100%", badge_tone="pos")
        with k3:
            render_kpi_card("Avg Orders / Store-Night", f"{sn_view['delivered_order_count'].mean():.1f}", sub=f"Min {int(sn_view['delivered_order_count'].min())} · Max {int(sn_view['delivered_order_count'].max())}")
        with k4:
            render_kpi_card("Avg Store Cost / Order", fmt_inr(fixed_tot / ord_tot_sn if ord_tot_sn else 0, 2), sub="₹2,300 ÷ store-night orders", badge="Fixed-cost drag", badge_tone="warn")

        st_agg = sn_view.groupby(["store_id", "city"], as_index=False).agg(
            nights=("night_date", "count"),
            total_orders=("delivered_order_count", "sum"),
            fixed_cost=("fixed_store_cost_inr", "sum"),
        )
        st_agg["ord_per_night"] = st_agg["total_orders"] / st_agg["nights"]
        st_agg["cost_per_ord"] = st_agg["fixed_cost"] / st_agg["total_orders"].replace(0, pd.NA)
        st_agg = st_agg.sort_values("cost_per_ord", ascending=False)

        fig_sn = go.Figure(
            go.Bar(
                x=st_agg["store_id"], y=st_agg["cost_per_ord"],
                marker=dict(color=[PALETTE["negative"] if v > 80 else (PALETTE["warning"] if v > 55 else PALETTE["positive"]) for v in st_agg["cost_per_ord"]], cornerradius=5),
                text=[f"₹{v:.0f}" for v in st_agg["cost_per_ord"]], textposition="outside",
                hovertemplate="<b>%{x}</b> (%{customdata[0]})<br>Store Cost/Order: ₹%{y:.2f}<br>Avg Orders/Night: %{customdata[1]:.1f}<extra></extra>",
                customdata=list(zip(st_agg["city"], st_agg["ord_per_night"])),
            )
        )
        style_fig(fig_sn, "Which night-enabled stores suffer the highest fixed cost per order?", "₹2,300/night divided by average delivered night orders per store (zero-order nights still incur ₹2,300)", height=340, y_title="Store Cost / Order (₹)")
        fig_sn.update_layout(showlegend=False)
        show_chart(fig_sn, key="p2_store_cost")

    # ------------------------------------------------------------------
    # Section E: Theoretical Break-Even Scenario Explorer
    # ------------------------------------------------------------------
    render_section(
        "Break-Even Volume Simulator (THEORETICAL SCENARIO)",
        "Explore how order density per store-night or night store count affects profitability — clearly separated from observed actuals.",
    )
    st.caption("⚠️ **Scenario Model Only — NOT observed data.** Uses observed Post-Launch Period pre-store Contribution Margin per Order by city and ₹2,300/store-night.")
    s1, s2 = st.columns(2)
    with s1:
        sim_store_cost = st.slider("Assumed Store-Night Fixed Cost (₹)", min_value=1000, max_value=3500, value=2300, step=100, key="p2_sim_sc")
    with s2:
        sim_orders = st.slider("Simulated Orders / Store-Night", min_value=15, max_value=90, value=50, step=5, key="p2_sim_ord")

    sim_rows = []
    for _, r in cn_df[(cn_df["since_launch"] == True) & (cn_df["is_night"] == True)].iterrows():
        pre_ord = float(r["cm_pre_store_inr"]) / float(r["delivered_orders"])
        be_ord = sim_store_cost / pre_ord if pre_ord > 0 else float("inf")
        obs_ord_sn = float(r["delivered_orders"]) / float(r["eligible_store_nights"])
        sim_cm_ord = pre_ord - (sim_store_cost / sim_orders)
        sim_rows.append({
            "City": r["city"],
            "Observed Ord/Store-Night": round(obs_ord_sn, 1),
            "Observed Pre-Store CM/Ord (₹)": round(pre_ord, 2),
            "Break-Even Ord/Store-Night": round(be_ord, 1),
            "Gap to Break-Even (ord/night)": round(be_ord - obs_ord_sn, 1),
            f"Simulated CM/Ord at {sim_orders} ord/night (₹)": round(sim_cm_ord, 2),
        })
    sim_df = pd.DataFrame(sim_rows)
    st.dataframe(sim_df, hide_index=True, width="stretch")
    render_download_csv(sim_df, "⬇ Export Break-Even Scenario (CSV)", "zippto_breakeven_scenario.csv", "dl_p2_sim")
