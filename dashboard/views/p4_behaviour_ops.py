"""Page 4 — Customer Behaviour & Operational Performance."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.charts import show_chart, style_fig
from dashboard.components.filters import FilterState, filter_order_cube
from dashboard.components.ui import (
    render_download_csv,
    render_hero,
    render_insight,
    render_kpi_card,
    render_section,
)
from dashboard.config import PALETTE, fmt_int, fmt_pct


def render(data: dict[str, pd.DataFrame], exp_json: dict, f: FilterState) -> None:
    render_hero(
        "Customer Behaviour & Operations",
        "Who orders at night — and how reliably are we delivering?",
        "Customer repeat engagement, order-frequency distributions, day/night overlap, SLA performance, hourly demand curves, and dark-store density.",
    )

    tab_cust, tab_ops = st.tabs(["Customer Behaviour", "Operational Performance"])

    # ------------------------------------------------------------------
    # TAB 1: Customer Behaviour (descriptive, NOT causal claims)
    # ------------------------------------------------------------------
    with tab_cust:
        st.caption("ℹ️ **Note:** Customer repeat and day-vs-night purchasing patterns shown here are *descriptive*. Causal treatment effects live on the **Free Delivery Experiment** page.")
        cm = data["mart_customer_night_metrics"]
        cm_flt = cm[cm["city"].isin(f.cities) & cm["experiment_group"].isin(f.exp_groups)].copy()

        night_buyers = cm_flt[cm_flt["post_launch_night_orders"] >= 1]
        n_nb = len(night_buyers)
        n_rep = int((night_buyers["post_launch_night_orders"] >= 2).sum())
        rep_pct = 100.0 * n_rep / n_nb if n_nb else 0.0
        avg_freq = float(night_buyers["post_launch_night_orders"].mean()) if n_nb else 0.0
        day_only = int(((cm_flt["post_launch_day_orders"] > 0) & (cm_flt["post_launch_night_orders"] == 0)).sum())
        night_only = int(((cm_flt["post_launch_day_orders"] == 0) & (cm_flt["post_launch_night_orders"] > 0)).sum())
        both_dn = int(((cm_flt["post_launch_day_orders"] > 0) & (cm_flt["post_launch_night_orders"] > 0)).sum())
        zero_all = int(((cm_flt["post_launch_day_orders"] == 0) & (cm_flt["post_launch_night_orders"] == 0)).sum())

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card(
                "Night Repeat Buyer Rate", fmt_pct(rep_pct, 2),
                sub=f"Customers with 2+ night orders ÷ ≥1 night order ({fmt_int(n_rep)} / {fmt_int(n_nb)})",
                badge="Post-Launch Period", badge_tone="acc",
                tooltip="Measures within-period repeat purchasing, not necessarily a sustained multi-week habit.",
            )
        with k2:
            render_kpi_card("Avg Night Orders / Buyer", f"{avg_freq:.2f}", sub="Conditional on ≥1 night order", badge="Median = 3 orders", badge_tone="neu")
        with k3:
            render_kpi_card("Both Day & Night Buyers", fmt_int(both_dn), sub=f"{100*both_dn/n_nb:.1f}% of night buyers also shop daytime" if n_nb else "—", badge="Cross-window habit", badge_tone="pos")
        with k4:
            render_kpi_card("Zero-Order Users (Post)", fmt_int(zero_all), sub=f"Out of {fmt_int(len(cm_flt))} assigned users", badge="Included in ITT denom", badge_tone="neu")

        c_l, c_r = st.columns([1.35, 1])
        with c_l:
            # Capped frequency histogram (1..10+)
            freq_clip = night_buyers["post_launch_night_orders"].clip(upper=10).astype(int)
            fc = freq_clip.value_counts().sort_index().reset_index()
            fc.columns = ["bucket", "customers"]
            fc["label"] = fc["bucket"].apply(lambda x: "10+" if x == 10 else str(x))

            fig_hist = go.Figure(
                go.Bar(
                    x=fc["label"], y=fc["customers"],
                    marker=dict(color=[PALETTE["control"] if b == 1 else PALETTE["night"] for b in fc["bucket"]], cornerradius=5),
                    text=[f"{int(v):,}" for v in fc["customers"]], textposition="outside",
                    hovertemplate="<b>%{x} night orders</b><br>Customers: %{y:,}<extra></extra>",
                )
            )
            style_fig(fig_hist, "How frequently do night buyers reorder?", "Distribution of post-launch night orders (Post-Launch Period, conditional on ≥1 night order)", height=340, x_title="Night Orders Placed (10+ grouped)", y_title="Customers")
            fig_hist.update_layout(showlegend=False)
            show_chart(fig_hist, key="p4_freq_hist")

        with c_r:
            seg_df = pd.DataFrame([
                {"Segment": "Day-Only", "Customers": day_only, "Color": PALETTE["day"]},
                {"Segment": "Both Day & Night", "Customers": both_dn, "Color": PALETTE["treatment"]},
                {"Segment": "Night-Only", "Customers": night_only, "Color": PALETTE["night"]},
                {"Segment": "No Post-Launch Orders", "Customers": zero_all, "Color": "#CBD5E1"},
            ])
            fig_seg = go.Figure(
                go.Bar(
                    y=seg_df["Segment"], x=seg_df["Customers"], orientation="h",
                    marker=dict(color=seg_df["Color"], cornerradius=6),
                    text=[f"{int(v):,} ({100*v/len(cm_flt):.1f}%)" for v in seg_df["Customers"]],
                    textposition="outside",
                    hovertemplate="<b>%{y}</b><br>%{x:,} assigned users<extra></extra>",
                )
            )
            style_fig(fig_seg, "How do assigned users split across Day vs Night?", "All post-launch assigned users in active City/Group slice", height=340, x_title="Assigned Customers")
            fig_seg.update_layout(showlegend=False, hovermode="y", xaxis_range=[0, float(seg_df["Customers"].max()) * 1.42])
            show_chart(fig_seg, key="p4_seg_dn")

        render_insight("86.3% of night buyers also order during the day (<b>7,740 of 8,968</b>), and <b>85.7%</b> of night buyers reorder ≥2 times — night demand is concentrated inside an engaged core cohort rather than brand-new users.")

        with st.expander("Explore Paginated Customer Night Summary Table (Top Active Buyers)"):
            search_cid = st.text_input("Search by Customer ID (e.g., C000123):", key="p4_cust_search")
            view_c = cm_flt[["customer_id", "city", "experiment_group", "pre_launch_orders", "post_launch_night_orders", "post_launch_day_orders", "post_launch_night_gmv", "post_launch_night_cm_inr"]].copy()
            if search_cid.strip():
                view_c = view_c[view_c["customer_id"].str.contains(search_cid.strip().upper(), na=False)]
            view_c = view_c.sort_values("post_launch_night_orders", ascending=False)
            page_size = 25
            total_pages = max(1, (len(view_c) + page_size - 1) // page_size)
            pg = st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1, key="p4_cust_pg")
            start_i = (pg - 1) * page_size
            st.caption(f"Showing rows {start_i + 1:,}–{min(start_i + page_size, len(view_c)):,} of {len(view_c):,}")
            st.dataframe(view_c.iloc[start_i : start_i + page_size], hide_index=True, width="stretch")
            render_download_csv(view_c.head(5000), "⬇ Export Filtered Customers (CSV, top 5,000)", "zippto_customer_night_summary.csv", "dl_p4_cust")

    # ------------------------------------------------------------------
    # TAB 2: Operational Performance
    # ------------------------------------------------------------------
    with tab_ops:
        cube = filter_order_cube(data["agg_order_cube"], f)
        if cube.empty:
            st.warning("No operational records match the active filter slice.")
            return

        tot_ord = int(cube["delivered_orders"].sum())
        ot_pct = 100.0 * float(cube["on_time_orders"].sum()) / tot_ord
        avg_del_min = float(cube["sum_delivered_minutes"].sum()) / tot_ord
        avg_prom_min = float(cube["sum_promised_minutes"].sum()) / tot_ord
        ref_rate = 100.0 * float(cube["refund_gmv"].sum()) / float(cube["gmv"].sum()) if float(cube["gmv"].sum()) > 0 else 0.0

        o1, o2, o3, o4 = st.columns(4)
        with o1:
            render_kpi_card("On-Time % (SLA)", fmt_pct(ot_pct, 2), sub=f"Delivered ≤ promised SLA", badge="15m Night · 10m Day", badge_tone="acc")
        with o2:
            render_kpi_card("Avg Delivery Time", f"{avg_del_min:.2f} min", sub=f"Avg promised: {avg_prom_min:.2f} min", badge=f"{avg_del_min - avg_prom_min:+.2f} min vs SLA", badge_tone="pos" if avg_del_min <= avg_prom_min else "neg")
        with o3:
            render_kpi_card("Refund Rate (% GMV)", fmt_pct(ref_rate, 2), sub=f"{fmt_int(cube['refunded_orders'].sum())} orders with refunds", badge="Orig-order attribution", badge_tone="warn")
        with o4:
            render_kpi_card("Active Stores", str(cube["store_id"].nunique()), sub=f"{len(f.cities)} selected cities", badge="28 total dark stores", badge_tone="neu")

        # Orders by hour + Rider cost overlay
        hr_agg = cube.groupby("order_hour_ist", as_index=False).agg(
            orders=("delivered_orders", "sum"),
            on_time=("on_time_orders", "sum"),
            rider_cost=("rider_cost_inr", "sum"),
        ).sort_values("order_hour_ist")
        hr_agg["on_time_pct"] = 100.0 * hr_agg["on_time"] / hr_agg["orders"]
        dim_hb = data["dim_hour_band"].sort_values("hour_ist")

        fig_hr = go.Figure()
        fig_hr.add_trace(
            go.Bar(
                x=hr_agg["order_hour_ist"], y=hr_agg["orders"], name="Delivered Orders",
                marker=dict(color=[PALETTE["night"] if h <= 3 else PALETTE["day"] for h in hr_agg["order_hour_ist"]], cornerradius=4),
                hovertemplate="<b>Hour %{x:02d}:00 IST</b><br>Orders: %{y:,}<br>On-time: %{customdata:.1f}%<extra></extra>",
                customdata=hr_agg["on_time_pct"],
            )
        )
        fig_hr.add_trace(
            go.Scatter(
                x=dim_hb["hour_ist"], y=dim_hb["rider_cost_per_order_inr"], name="Rider Cost / Order (₹)",
                yaxis="y2", mode="lines+markers", line=dict(color=PALETTE["warning"], width=2.4),
                marker=dict(size=6),
                hovertemplate="<b>Hour %{x:02d}:00 IST</b><br>Rider cost: ₹%{y:.0f}/order<extra></extra>",
            )
        )
        style_fig(
            fig_hr,
            "When do orders peak vs when are rider costs highest?",
            "Indigo = business Night (00–03 IST, ₹58/order) · Early/Late shoulders (04–05 & 22–23): ₹42 · Core day (06–21): ₹34",
            height=365, x_title="Hour of Day (IST)", y_title="Delivered Orders",
        )
        fig_hr.update_layout(
            xaxis=dict(dtick=1),
            yaxis2=dict(title="Rider Cost (₹/order)", overlaying="y", side="right", showgrid=False, range=[0, 72], tickfont=dict(size=11, color=PALETTE["warning"])),
        )
        show_chart(fig_hr, key="p4_hourly_ops")

        # City × Hour On-Time % heatmap + Delivery-time distribution
        ol, or_ = st.columns(2)
        with ol:
            oh = cube.groupby(["city", "hour_band", "hour_band_sort"], as_index=False).agg(ord=("delivered_orders", "sum"), ot=("on_time_orders", "sum"))
            oh["ot_pct"] = 100.0 * oh["ot"] / oh["ord"]
            piv_ot = oh.pivot(index="city", columns="hour_band", values="ot_pct")
            col_ord = [c for c in ["00-03 Night", "06-11 Morning", "12-16 Afternoon", "17-21 Evening", "22-23 Late Evening"] if c in piv_ot.columns]
            piv_ot = piv_ot.reindex(columns=col_ord)
            fig_ot = go.Figure(
                go.Heatmap(
                    z=piv_ot.values, x=piv_ot.columns, y=piv_ot.index,
                    text=[[f"{v:.1f}%" if pd.notna(v) else "—" for v in r] for r in piv_ot.values],
                    texttemplate="%{text}", colorscale="RdYlGn", zmin=60, zmax=85,
                    colorbar=dict(title=dict(text="On-Time %", side="right"), thickness=12),
                    hovertemplate="<b>%{y} · %{x}</b><br>On-Time: %{text}<extra></extra>",
                )
            )
            style_fig(fig_ot, "Where is delivery SLA strongest vs tightest?", "On-Time % (Night SLA = 15 min vs Day SLA = 10 min)", height=320, margin_top=62)
            fig_ot.update_layout(hovermode="closest")
            show_chart(fig_ot, key="p4_ot_heatmap")

        with or_:
            adt = data["agg_delivery_time"]
            am = adt["city"].isin(f.cities) & adt["experiment_group"].isin(f.exp_groups)
            if f.week_range[0] >= 9:
                am &= adt["since_launch"] == True
            elif f.week_range[1] <= 8:
                am &= adt["since_launch"] == False
            if f.day_night == "Night (00–03 IST)":
                am &= adt["day_night_band"] == "Night"
            elif f.day_night == "Day (06–23 IST)":
                am &= adt["day_night_band"] == "Day"
            adt_f = adt.loc[am].groupby(["day_night_band", "delivered_minutes"], as_index=False)["orders"].sum()

            fig_dt = go.Figure()
            for band, col, sla in [("Day", PALETTE["day"], 10), ("Night", PALETTE["night"], 15)]:
                sub = adt_f[adt_f["day_night_band"] == band].sort_values("delivered_minutes")
                if sub.empty:
                    continue
                fig_dt.add_trace(
                    go.Bar(
                        x=sub["delivered_minutes"], y=sub["orders"], name=f"{band} (SLA {sla}m)",
                        marker=dict(color=col, opacity=0.78),
                        hovertemplate=f"<b>{band}</b><br>Delivered in %{{x:.0f}} min<br>Orders: %{{y:,}}<extra></extra>",
                    )
                )
            style_fig(fig_dt, "Delivered minutes vs promised SLA", "Night gets a 15-min promise (vs 10-min day), driving higher on-time %", height=320, x_title="Delivered Minutes", y_title="Orders")
            fig_dt.update_layout(barmode="overlay")
            show_chart(fig_dt, key="p4_deliv_dist")

        # Store-level density
        st_d = cube.groupby(["store_id", "city"], as_index=False).agg(orders=("delivered_orders", "sum"), ot=("on_time_orders", "sum"))
        st_d["ot_pct"] = 100.0 * st_d["ot"] / st_d["orders"]
        st_d = st_d.sort_values("orders", ascending=False)
        fig_st = go.Figure(
            go.Bar(
                x=st_d["store_id"], y=st_d["orders"],
                marker=dict(color=PALETTE["day"], cornerradius=4),
                hovertemplate="<b>%{x}</b> (%{customdata[0]})<br>Orders: %{y:,}<br>On-time: %{customdata[1]:.1f}%<extra></extra>",
                customdata=list(zip(st_d["city"], st_d["ot_pct"])),
            )
        )
        style_fig(fig_st, "How evenly is order volume distributed across dark stores?", "Delivered orders per store in active filter slice", height=300, y_title="Delivered Orders")
        fig_st.update_layout(showlegend=False)
        show_chart(fig_st, key="p4_store_density")
