"""Global sidebar filter controls & exact additive cube filtering helpers."""

from __future__ import annotations

from dataclasses import dataclass
import pandas as pd
import streamlit as st

from dashboard.config import ALL_CITIES, HOUR_BAND_ORDER


@dataclass
class FilterState:
    period_preset: str
    week_range: tuple[int, int]
    cities: list[str]
    day_night: str
    hour_bands: list[str]
    exp_groups: list[str]


def _reset_filters() -> None:
    st.session_state["flt_period"] = "Post-Launch Period"
    st.session_state["flt_weeks"] = (9, 16)
    st.session_state["flt_cities"] = ALL_CITIES.copy()
    st.session_state["flt_day_night"] = "All"
    st.session_state["flt_hour_bands"] = HOUR_BAND_ORDER.copy()
    st.session_state["flt_exp_groups"] = ["control", "free_delivery"]


def render_global_filters() -> FilterState:
    """Render global filters in sidebar and return active FilterState."""
    if "flt_period" not in st.session_state:
        _reset_filters()

    st.sidebar.markdown("---")
    st.sidebar.markdown("**GLOBAL FILTERS**")

    period_opts = ["Post-Launch Period", "All 16 Weeks (W1–W16)", "Pre-Launch Period", "Custom"]
    period = st.sidebar.selectbox(
        "Time Window",
        period_opts,
        key="flt_period",
        help="Night delivery & free-delivery experiment launched Monday 28 Sep 2026 (Post-Launch Period: 28 Sep – 22 Nov 2026).",
    )
    if period == "Post-Launch Period":
        st.session_state["flt_weeks"] = (9, 16)
    elif period == "All 16 Weeks (W1–W16)":
        st.session_state["flt_weeks"] = (1, 16)
    elif period == "Pre-Launch Period":
        st.session_state["flt_weeks"] = (1, 8)

    week_range = st.sidebar.slider("Weeks", min_value=1, max_value=16, key="flt_weeks")

    cities = st.sidebar.multiselect(
        "Cities",
        options=ALL_CITIES,
        key="flt_cities",
        help="All four operating cities (canonical names).",
    )
    if not cities:
        cities = ALL_CITIES.copy()

    day_night = st.sidebar.selectbox(
        "Day / Night Band",
        ["All", "Night (00–03 IST)", "Day (06–23 IST)"],
        key="flt_day_night",
    )

    hour_bands = st.sidebar.multiselect(
        "Hour Bands",
        options=HOUR_BAND_ORDER,
        key="flt_hour_bands",
    )
    if not hour_bands:
        hour_bands = HOUR_BAND_ORDER.copy()

    exp_groups = st.sidebar.multiselect(
        "Experiment Group",
        options=["control", "free_delivery"],
        key="flt_exp_groups",
    )
    if not exp_groups:
        exp_groups = ["control", "free_delivery"]

    st.sidebar.button("↺ Reset All Filters", on_click=_reset_filters, width="stretch")

    return FilterState(
        period_preset=period,
        week_range=(int(week_range[0]), int(week_range[1])),
        cities=cities,
        day_night=day_night,
        hour_bands=hour_bands,
        exp_groups=exp_groups,
    )


def render_active_filter_bar(f: FilterState, dim_date: pd.DataFrame) -> None:
    """Display compact active-filter pill strip below page hero."""
    wk_df = dim_date[(dim_date["week_num"] >= f.week_range[0]) & (dim_date["week_num"] <= f.week_range[1])]
    d_min = str(wk_df["date_key"].min())[:10] if len(wk_df) else "—"
    d_max = str(wk_df["date_key"].max())[:10] if len(wk_df) else "—"
    city_txt = "All 4 cities" if len(f.cities) == 4 else ", ".join(f.cities)
    hb_txt = "All bands" if len(f.hour_bands) == len(HOUR_BAND_ORDER) else f"{len(f.hour_bands)} bands"
    exp_txt = "Both groups" if len(f.exp_groups) == 2 else ", ".join(f.exp_groups)

    st.markdown(
        f'<div class="zo-filter-bar">'
        f'<b>Selected Date Range:</b>&nbsp;'
        f'<span class="zo-filter-chip">W{f.week_range[0]}–W{f.week_range[1]} ({d_min} → {d_max})</span>'
        f'<span class="zo-filter-chip">{city_txt}</span>'
        f'<span class="zo-filter-chip">{f.day_night}</span>'
        f'<span class="zo-filter-chip">{hb_txt}</span>'
        f'<span class="zo-filter-chip">{exp_txt}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


def filter_order_cube(cube: pd.DataFrame, f: FilterState) -> pd.DataFrame:
    """Apply global FilterState consistently to agg_order_cube."""
    m = (
        (cube["week_num"] >= f.week_range[0])
        & (cube["week_num"] <= f.week_range[1])
        & (cube["city"].isin(f.cities))
        & (cube["hour_band"].isin(f.hour_bands))
        & (cube["experiment_group"].isin(f.exp_groups))
    )
    if f.day_night == "Night (00–03 IST)":
        m &= cube["is_night"] == True
    elif f.day_night == "Day (06–23 IST)":
        m &= cube["is_night"] == False
    return cube.loc[m].copy()


def filter_store_night_costs(sn: pd.DataFrame, f: FilterState) -> pd.DataFrame:
    """Filter store-night cost table to match global period & city selection."""
    if f.day_night == "Day (06–23 IST)" or "00-03 Night" not in f.hour_bands:
        return sn.iloc[0:0].copy()
    m = (
        (sn["week_num"] >= f.week_range[0])
        & (sn["week_num"] <= f.week_range[1])
        & (sn["city"].isin(f.cities))
    )
    return sn.loc[m].copy()


def compute_unallocated_for_slice(sn_filtered: pd.DataFrame, f: FilterState) -> float:
    """Include unallocated (zero-order) store-night fixed costs when viewing all groups."""
    if len(sn_filtered) == 0 or len(f.exp_groups) < 2:
        return 0.0
    return float(sn_filtered["unallocated_store_cost_inr"].sum())
