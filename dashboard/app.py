"""Zippto Night Owl — Premium Interactive Analytics Dashboard.

Run locally:
    streamlit run dashboard/app.py

Force Parquet deployment mode locally to verify cloud parity:
    ZIPPTO_DATA_SOURCE=parquet streamlit run dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure project root is importable regardless of working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.components.filters import render_active_filter_bar, render_global_filters
from dashboard.components.ui import inject_css
from dashboard.data_loader import (
    load_all_tables,
    load_city_q12_heterogeneity,
    load_experiment_json,
    load_group_totals,
    load_novelty_interaction_tests,
    load_parquet_manifest,
    resolve_data_source,
)
from dashboard.views import (
    p1_executive_overview,
    p2_unit_economics,
    p3_experiment,
    p4_behaviour_ops,
    p5_data_quality,
)

PAGES = [
    "Executive Overview",
    "Unit Economics",
    "Free Delivery Experiment",
    "Behaviour & Operations",
    "Data Quality & Methodology",
]


def main() -> None:
    st.set_page_config(
        page_title="Zippto Night Owl · Analytics",
        page_icon="🦉",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_css()

    source = resolve_data_source()
    data = load_all_tables(source)
    exp_json = load_experiment_json()
    city_q12 = load_city_q12_heterogeneity()
    group_totals = load_group_totals()
    nov_tests = load_novelty_interaction_tests()
    pq_manifest = load_parquet_manifest()

    # Midnight-navy Sidebar Branding & Navigation (single-line HTML)
    st.sidebar.markdown(
        '<div class="zo-brand">'
        '<div class="zo-brand-title">🦉 Zippto</div>'
        '<div class="zo-brand-sub">Night Owl Analytics</div>'
        '<div class="zo-src-badge">● Validated Data</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    page = st.sidebar.radio("Navigation", PAGES, index=0, label_visibility="collapsed")
    filters = render_global_filters()

    st.sidebar.markdown("---")
    st.sidebar.caption(
        "**Observation Window**\n"
        "16 weeks · 3 Aug – 22 Nov 2026\n"
        "Night launch: 28 Sep 2026 (Post-Launch Period)\n"
        "316,981 delivered orders · 42,000 users"
    )

    # Render active filter pill strip only on slice-responsive pages
    if page in ("Executive Overview", "Unit Economics", "Behaviour & Operations"):
        render_active_filter_bar(filters, data["dim_date"])

    if page == "Executive Overview":
        p1_executive_overview.render(data, exp_json, filters)
    elif page == "Unit Economics":
        p2_unit_economics.render(data, exp_json, filters)
    elif page == "Free Delivery Experiment":
        p3_experiment.render(data, exp_json, city_q12, group_totals, nov_tests, filters)
    elif page == "Behaviour & Operations":
        p4_behaviour_ops.render(data, exp_json, filters)
    else:
        p5_data_quality.render(data, pq_manifest, source, filters)


if __name__ == "__main__":
    main()
