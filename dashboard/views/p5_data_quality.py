"""Page 5 — Data Quality, Reconciliation & Methodology."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.charts import show_chart, style_fig
from dashboard.components.filters import FilterState
from dashboard.components.ui import render_download_csv, render_hero, render_kpi_card, render_section
from dashboard.config import PALETTE, fmt_int


def render(data: dict[str, pd.DataFrame], pq_manifest: dict, source: str, f: FilterState) -> None:
    render_hero(
        "Data Quality, Audit & Methodology",
        "Transparent lineage from 340,249 raw rows to 316,981 trusted orders",
        "Full M1–M4 validation ledger, cleaning rules, accounting definitions, known dataset limitations, and searchable Q1–Q12 answer table.",
    )

    recon = data["audit_reconciliation_summary"]
    dq = data["audit_dq_validation_results"]
    ingest = data["meta_ingestion_log"]
    city_rep = data["audit_city_report"]
    ts_rep = data["audit_timestamp_report"]
    dup_sum = data["audit_dup_summary"]
    qa = data["business_question_answers"].sort_values("question_no")

    n_pass = int((dq["status"] == "PASS").sum())
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Raw Order Rows", "340,249", sub="316,981 delivered after cleaning", badge="0 quarantined rows", badge_tone="pos")
    with k2:
        render_kpi_card("Duplicates Removed", "3,702", sub="1,133 exact + 2,569 cross-format", badge="0 field conflicts", badge_tone="pos")
    with k3:
        render_kpi_card("UTC Timestamps Fixed", "102,224", sub="30.04% of raw rows (legacy_pos)", badge="Converted → IST", badge_tone="acc")
    with k4:
        render_kpi_card("Automated DQ Checks", f"{n_pass} / {len(dq)}", sub=f"Active source: Validated Data ({source.upper()})", badge="ALL PASS" if n_pass == len(dq) else "REVIEW", badge_tone="pos" if n_pass == len(dq) else "neg", value_tone="pos")

    # ------------------------------------------------------------------
    # Searchable Q1–Q12 Answer Table
    # ------------------------------------------------------------------
    render_section("All 12 Business Questions (Q1–Q12)", "Official answers pulled directly from mart.business_question_answers.")
    q_search = st.text_input("Search questions, answers, or SQL definitions:", placeholder="e.g., refund, Bengaluru, repeat, UTC, Q12...", key="p5_q_search")
    qa_f = qa.copy()
    if q_search.strip():
        s = q_search.strip().lower()
        qa_f = qa_f[
            qa_f["question"].str.lower().str.contains(s, na=False)
            | qa_f["result_value"].str.lower().str.contains(s, na=False)
            | qa_f["definition_notes"].str.lower().str.contains(s, na=False)
            | ("q" + qa_f["question_no"].astype(str)).str.contains(s, na=False)
        ]

    for _, r in qa_f.iterrows():
        qno = int(r["question_no"])
        with st.expander(f"Q{qno}. {r['question']}"):
            st.markdown(f"**Answer:** `{r['result_value']}`")
            st.markdown(f"**Result Detail:** {r['result_detail']}")
            st.markdown(f"**Definitions & Denominator:** {r['definition_notes']}")
            st.code(r["sql_query"], language="sql")

    render_download_csv(qa, "⬇ Export Q1–Q12 Answer Table (CSV)", "zippto_q1_q12_answers.csv", "dl_p5_q")

    # ------------------------------------------------------------------
    # Reconciliation & Issue Summary
    # ------------------------------------------------------------------
    render_section("Row Reconciliation & Cleaning Impact", "Exact bridge from raw.orders to disjoint staging event classes.")
    c_l, c_r = st.columns([1.2, 1])
    with c_l:
        rec_plot = pd.DataFrame([
            {"Stage": "Delivered Orders (clean)", "Rows": 316981, "Color": PALETTE["positive"]},
            {"Stage": "Refund Events (-R)", "Rows": 10005, "Color": PALETTE["warning"]},
            {"Stage": "Cancelled Orders", "Rows": 8661, "Color": PALETTE["control"]},
            {"Stage": "Duplicates Removed", "Rows": 3702, "Color": PALETTE["negative"]},
            {"Stage": "Test Orders Excluded", "Rows": 900, "Color": "#94A3B8"},
        ]).sort_values("Rows", ascending=True)
        fig_rec = go.Figure(
            go.Bar(
                y=rec_plot["Stage"], x=rec_plot["Rows"], orientation="h",
                marker=dict(color=rec_plot["Color"], cornerradius=5),
                text=[f"{int(v):,}" for v in rec_plot["Rows"]], textposition="outside",
                hovertemplate="<b>%{y}</b><br>%{x:,} rows<extra></extra>",
            )
        )
        style_fig(fig_rec, "How do all 340,249 raw.orders rows reconcile?", "Exact disjoint sum = 340,249 (reconciliation_diff = 0)", height=295, x_title="Row Count")
        fig_rec.update_layout(showlegend=False, hovermode="y", xaxis_range=[0, 390000])
        show_chart(fig_rec, key="p5_recon")

    with c_r:
        nc = city_rep[city_rep["city_issue_type"] != "CANONICAL"].sort_values("raw_row_count", ascending=True)
        fig_c = go.Figure(
            go.Bar(
                y=[f"'{v}'" for v in nc["city_raw"]], x=nc["raw_row_count"], orientation="h",
                marker=dict(color=PALETTE["treatment"], cornerradius=4),
                text=[f"{int(v):,}" for v in nc["raw_row_count"]], textposition="outside",
                hovertemplate="Raw %{y} → <b>%{customdata}</b><br>%{x:,} rows<extra></extra>",
                customdata=nc["canonical_city"],
            )
        )
        style_fig(fig_c, "Which 9 non-canonical city spellings were fixed?", "102,359 raw rows standardised to 4 canonical cities (0 unmapped)", height=295, x_title="Raw Rows")
        fig_c.update_layout(showlegend=False, hovermode="y", xaxis_range=[0, 20000])
        show_chart(fig_c, key="p5_city_clean")

    # ------------------------------------------------------------------
    # Expandable Audit Tables & Methodology
    # ------------------------------------------------------------------
    render_section("Methodology, Audit Logs & Known Limitations", "Expand any panel to inspect exact SQL rules, schemas, and automated tests.")

    with st.expander("1. Raw Dataset Inventory & Ingestion Audit (meta.ingestion_log)"):
        st.dataframe(ingest, hide_index=True, width="stretch")
        if pq_manifest:
            st.caption(f"Deployment Parquet bundle: **{len(pq_manifest.get('artifacts', []))} ZSTD files**, total size **{pq_manifest.get('total_mib', 0):.3f} MiB** (DuckDB source `152.51 MiB` stays gitignored).")

    with st.expander("2. Duplicate Resolution & Timestamp Standardisation Summary"):
        st.markdown("**Duplicate Resolution Audit (3,702 groups → 0 conflicts after standardisation)**")
        st.dataframe(dup_sum, hide_index=True, width="stretch")
        st.markdown("**Timestamp Format & Timezone Audit**")
        st.dataframe(ts_rep, hide_index=True, width="stretch")

    with st.expander("3. Automated Data-Quality Validation Results (36 Checks)"):
        st.dataframe(dq, hide_index=True, width="stretch")
        render_download_csv(dq, "⬇ Export DQ Results (CSV)", "zippto_dq_results.csv", "dl_p5_dq")

    with st.expander("4. Financial & Statistical Methodology Definitions"):
        st.markdown(
            "\n".join([
                "- **GMV:** Gross pre-discount, pre-refund merchandise value on unique non-test `DELIVERED` orders.",
                "- **Net Revenue:** `0.22 × (GMV − discount − refund_gmv_abs) + delivery_fee` *(per `cost_sheet.json`; full refunds carry `refund_gmv_signed = −gmv` and `refund_discount = 0`, preventing double-counting discounts).*",
                "- **Contribution Margin:** `Net Revenue − rider_cost_per_order − ₹7 packaging − allocated_night_store_cost` (and aggregate night CM explicitly subtracts any unallocated zero-order store-night costs).",
                "- **Night vs Day:** Night = `00:00–03:59 IST`; Day = `06:00–23:59 IST`. Rider cost bands are `₹58` (`00–03`), `₹42` (`04–05`, `22–23`), and `₹34` (`06–21`).",
                "- **Refund Attribution:** All `10,005` `-R` refund rows carry an exact `+6.00 h` lag from the original order. For Q2, Q6, and Q9, refunds are attributed to the **original order's timestamp & city** (preventing `2,946` evening refunds from leaking into night and `36` Sunday-evening refunds from leaking onto `2026-11-23`).",
                "- **Store-Night Calendar:** Complete `CROSS JOIN` of `16` night-enabled stores × `56` post-launch nights (`2026-09-28` to `2026-11-22`) = `896` store-nights × `₹2,300` = **`₹20,60,800`**.",
                "- **Experiment Inference:** Customer-level ITT (`n = 42,000`, incl. zero-order users); 5,000-draw customer bootstrap (`seed = 42`) for skewed counts/CM and clustered ratios (`AOV`, `CM/order`); Holm-Bonferroni correction across secondary tests; 7-df cluster-robust Wald test + customer-level linear slopes for weekly novelty.",
            ])
        )

    with st.expander("5. Known Dataset Limitations & Unresolved Caveats"):
        st.markdown(
            "\n".join([
                "- **No `items.csv` or `promos.csv`:** Referenced in the challenge brief (`ACCIOjobs.md`) but absent from the released zip (`zippto_dataset` v1.1). SKU/basket composition cannot be analysed.",
                "- **No daytime fixed store costs:** `cost_sheet.json` provides *incremental night* store-night costs (`₹2,300`) only — daytime CM reflects variable costs only.",
                "- **Night-only free delivery:** The treatment waived only the **`₹25` night delivery fee**; daytime orders remained `₹15` for both groups.",
                "- **8-week observation horizon:** Treatment lift hit `−0.03%` by Week 16; longer-term habit formation beyond Week 16 cannot be directly measured.",
                "- **Shared store/rider capacity (SUTVA):** Both arms share the same 16 night-enabled stores and rider pool; pre-store CM per assigned customer is reported alongside post-store CM to isolate variable margin impact.",
            ])
        )
