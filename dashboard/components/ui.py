"""Custom CSS design system & reusable UI building blocks for Zippto BI.

IMPORTANT:
- All HTML passed to st.markdown(..., unsafe_allow_html=True) MUST be emitted
  without leading 4+ space indentation or blank lines, because CommonMark parses
  indented lines after blank lines / empty tags as <pre><code> blocks.
- Main-canvas CSS explicitly enforces high-contrast light colors so browser or
  Streamlit dark-mode preferences never turn text white on light backgrounds.
"""

from __future__ import annotations

import html
import pandas as pd
import streamlit as st

from dashboard.config import PALETTE


def inject_css() -> None:
    """Apply a crisp, dark-mode-proof executive light BI theme over Streamlit."""
    css = f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans:wght@400;500;600;700;800&display=swap');

:root {{
    color-scheme: light !important;
}}

html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
    font-family: 'Inter', 'Noto Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif !important;
    background-color: {PALETTE['bg']} !important;
    color: {PALETTE['navy']} !important;
    color-scheme: light !important;
}}

/* Main layout margins & spacing */
[data-testid="stMainBlockContainer"], .block-container {{
    padding-top: 2.2rem !important;
    padding-bottom: 3rem !important;
    padding-left: 2.2rem !important;
    padding-right: 2.2rem !important;
    max-width: 1440px !important;
}}

/* Top header bar: crisp light surface + visible dark controls & expand arrow */
header[data-testid="stHeader"] {{
    background: rgba(244, 246, 250, 0.94) !important;
    backdrop-filter: blur(8px);
    border-bottom: 1px solid #E2E8F0 !important;
}}
header[data-testid="stHeader"] button,
header[data-testid="stHeader"] a,
header[data-testid="stHeader"] span,
header[data-testid="stHeader"] [data-testid="stToolbarActionButtonLabel"],
header[data-testid="stHeader"] [data-testid="stAppDeployButton"] button {{
    color: #0F172A !important;
}}
header[data-testid="stHeader"] svg {{
    fill: #0F172A !important;
    color: #0F172A !important;
    stroke: #0F172A !important;
}}
[data-testid="stExpandSidebarButton"],
[data-testid="collapsedControl"] button {{
    background: #FFFFFF !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    color: #0F172A !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08) !important;
}}
[data-testid="stExpandSidebarButton"] svg,
[data-testid="collapsedControl"] svg {{
    fill: #0F172A !important;
    color: #0F172A !important;
    stroke: #0F172A !important;
}}

/* Explicit light-mode contrast for ALL main-area Streamlit widgets */
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4,
[data-testid="stMain"] h5,
[data-testid="stMain"] h6,
[data-testid="stMain"] label,
[data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stMain"] [data-testid="stRadio"] label p,
[data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] li,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] strong,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] b {{
    color: #0F172A !important;
}}
[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stMain"] [data-testid="stCaptionContainer"] p {{
    color: #475569 !important;
}}

/* Inline code inside main area (never black boxes!) */
[data-testid="stMain"] code {{
    background-color: #EEF2FF !important;
    color: #3730A3 !important;
    border: 1px solid #C7D2FE !important;
    border-radius: 5px !important;
    padding: 0.1rem 0.35rem !important;
    font-size: 0.82em !important;
}}
[data-testid="stMain"] pre,
[data-testid="stMain"] [data-testid="stCode"] pre {{
    background-color: #F8FAFC !important;
    color: #0F172A !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 8px !important;
}}
[data-testid="stMain"] pre code {{
    background: transparent !important;
    border: none !important;
    color: #0F172A !important;
    padding: 0 !important;
}}

/* Expanders: crisp white cards with dark legible headers & arrows */
[data-testid="stMain"] [data-testid="stExpander"] {{
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 10px !important;
    margin-bottom: 0.5rem !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03) !important;
    overflow: hidden;
}}
[data-testid="stMain"] [data-testid="stExpander"] details {{
    background: #FFFFFF !important;
    border: none !important;
}}
[data-testid="stMain"] [data-testid="stExpander"] summary {{
    background: #FFFFFF !important;
    color: #0F172A !important;
    padding: 0.65rem 0.9rem !important;
    font-weight: 500 !important;
}}
[data-testid="stMain"] [data-testid="stExpander"] summary:hover {{
    background: #F8FAFC !important;
}}
[data-testid="stMain"] [data-testid="stExpander"] summary p,
[data-testid="stMain"] [data-testid="stExpander"] summary span,
[data-testid="stMain"] [data-testid="stExpander"] summary strong {{
    color: #0F172A !important;
}}
[data-testid="stMain"] [data-testid="stExpander"] summary svg {{
    fill: #334155 !important;
    color: #334155 !important;
}}

/* Text inputs, number inputs & selectboxes in main area */
[data-testid="stMain"] input[type="text"],
[data-testid="stMain"] input[type="number"],
[data-testid="stMain"] [data-baseweb="input"] > div,
[data-testid="stMain"] [data-baseweb="select"] > div {{
    background-color: #FFFFFF !important;
    border-color: #CBD5E1 !important;
    color: #0F172A !important;
    border-radius: 8px !important;
}}
[data-testid="stMain"] input::placeholder {{
    color: #94A3B8 !important;
}}
[data-testid="stMain"] [data-baseweb="select"] svg {{
    fill: #334155 !important;
    color: #334155 !important;
}}
[data-testid="stMain"] [data-baseweb="popover"] *,
div[data-baseweb="popover"] ul li,
div[data-baseweb="popover"] div[role="option"] {{
    background-color: #FFFFFF !important;
    color: #0F172A !important;
}}
div[data-baseweb="popover"] div[role="option"]:hover,
div[data-baseweb="popover"] li[aria-selected="true"] {{
    background-color: #EEF2FF !important;
    color: #3730A3 !important;
}}

/* Download / regular buttons in main area */
[data-testid="stMain"] .stDownloadButton button,
[data-testid="stMain"] .stButton button {{
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
}}
[data-testid="stMain"] .stDownloadButton button:hover,
[data-testid="stMain"] .stButton button:hover {{
    background-color: #EEF2FF !important;
    border-color: #6366F1 !important;
    color: #3730A3 !important;
}}

/* Tabs in main area */
[data-testid="stMain"] [data-baseweb="tab-list"] {{
    border-bottom: 1px solid #CBD5E1 !important;
    gap: 0.5rem;
}}
[data-testid="stMain"] button[data-baseweb="tab"] p {{
    color: #475569 !important;
    font-weight: 600 !important;
}}
[data-testid="stMain"] button[data-baseweb="tab"][aria-selected="true"] p {{
    color: #4F46E5 !important;
}}

/* Slider values in main area */
[data-testid="stMain"] [data-testid="stSliderTickBarMin"],
[data-testid="stMain"] [data-testid="stSliderTickBarMax"],
[data-testid="stMain"] [data-testid="stThumbValue"] {{
    color: #0F172A !important;
}}

/* Info/warning/caption alert boxes */
[data-testid="stMain"] [data-testid="stAlert"] {{
    border-radius: 10px !important;
}}

/* Radio horizontal pills in main area */
[data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] {{
    gap: 0.65rem;
    flex-wrap: wrap;
}}
[data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label {{
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 8px !important;
    padding: 0.35rem 0.75rem !important;
}}
[data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {{
    background: #EEF2FF !important;
    border-color: #6366F1 !important;
}}

/* =========================================================================
   MIDNIGHT-NAVY SIDEBAR
   ========================================================================= */
section[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, #0B1221 0%, #111C33 100%) !important;
    border-right: 1px solid #1E293B !important;
}}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong,
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] label p {{
    color: #E2E8F0 !important;
}}
/* Sidebar collapse arrow button */
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,
section[data-testid="stSidebar"] button[aria-label*="Collapse"] {{
    background: rgba(255, 255, 255, 0.12) !important;
    border: 1px solid rgba(255, 255, 255, 0.25) !important;
    border-radius: 8px !important;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
section[data-testid="stSidebar"] button[aria-label*="Collapse"] svg,
section[data-testid="stSidebar"] [data-baseweb="select"] svg,
section[data-testid="stSidebar"] [data-testid="stTooltipIcon"] svg {{
    fill: #E2E8F0 !important;
    color: #E2E8F0 !important;
    stroke: #E2E8F0 !important;
}}
section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div,
section[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] > div {{
    background-color: #1A2742 !important;
    border: 1px solid #334873 !important;
    color: #F8FAFC !important;
    border-radius: 8px !important;
}}
section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] span,
section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] div,
section[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] input {{
    color: #F8FAFC !important;
}}
section[data-testid="stSidebar"] .stMultiSelect span[data-baseweb="tag"] {{
    background-color: #4F46E5 !important;
    color: #FFFFFF !important;
    border-radius: 6px !important;
}}
section[data-testid="stSidebar"] .stMultiSelect span[data-baseweb="tag"] svg {{
    fill: #FFFFFF !important;
}}
section[data-testid="stSidebar"] hr {{
    border-color: #243352 !important;
    margin: 0.75rem 0 !important;
}}
section[data-testid="stSidebar"] [data-testid="stThumbValue"],
section[data-testid="stSidebar"] [data-testid="stSliderTickBarMin"],
section[data-testid="stSidebar"] [data-testid="stSliderTickBarMax"] {{
    color: #E2E8F0 !important;
}}
section[data-testid="stSidebar"] .stButton button {{
    background-color: #1E2D4C !important;
    border: 1px solid #334873 !important;
    color: #F1F5F9 !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}}
section[data-testid="stSidebar"] .stButton button:hover {{
    background-color: #4F46E5 !important;
    border-color: #818CF8 !important;
}}
section[data-testid="stSidebar"] .stRadio > div {{
    gap: 0.25rem;
}}
section[data-testid="stSidebar"] .stRadio label {{
    background: transparent !important;
    border-radius: 8px !important;
    padding: 0.48rem 0.65rem !important;
    margin: 0 !important;
    border: 1px solid transparent !important;
}}
section[data-testid="stSidebar"] .stRadio label:hover {{
    background: rgba(99, 102, 241, 0.18) !important;
}}
section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:has(input:checked) {{
    background: rgba(79, 70, 229, 0.35) !important;
    border: 1px solid rgba(129, 140, 248, 0.55) !important;
}}
section[data-testid="stSidebar"] .stRadio label p {{
    font-size: 0.87rem !important;
    font-weight: 500 !important;
    color: #F1F5F9 !important;
}}

/* =========================================================================
   CUSTOM COMPONENTS (Hero, KPI Cards, Sections, Findings, Filter Bar)
   ========================================================================= */
.zo-hero {{
    background: linear-gradient(135deg, #0F172A 0%, #1E293B 65%, #312E81 100%);
    border-radius: 14px;
    padding: 1.4rem 1.7rem;
    margin-bottom: 1.1rem;
    color: #FFFFFF;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.10);
}}
.zo-hero-kicker {{
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.11em;
    color: #A5B4FC;
    font-weight: 700;
    margin-bottom: 0.3rem;
}}
.zo-hero-title {{
    font-size: 1.52rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 0;
    line-height: 1.22;
    color: #FFFFFF;
}}
.zo-hero-sub {{
    font-size: 0.89rem;
    color: #CBD5E1;
    margin: 0.35rem 0 0 0;
    line-height: 1.45;
}}

.zo-kpi {{
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 1rem 1.1rem;
    min-height: 132px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    margin-bottom: 0.5rem;
}}
.zo-kpi-top {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.4rem;
    margin-bottom: 0.35rem;
}}
.zo-kpi-label {{
    font-size: 0.73rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #64748B;
    line-height: 1.25;
}}
.zo-kpi-info {{
    font-size: 0.78rem;
    color: #94A3B8;
    cursor: help;
    flex-shrink: 0;
}}
.zo-kpi-val {{
    font-size: 1.52rem;
    font-weight: 800;
    letter-spacing: -0.025em;
    color: #0F172A;
    line-height: 1.15;
    word-break: break-word;
}}
.zo-kpi-val.pos {{ color: {PALETTE['positive']}; }}
.zo-kpi-val.neg {{ color: {PALETTE['negative']}; }}
.zo-kpi-val.accent {{ color: {PALETTE['treatment']}; }}
.zo-kpi-sub {{
    font-size: 0.77rem;
    color: #64748B;
    margin-top: 0.38rem;
    line-height: 1.35;
}}
.zo-pill {{
    display: inline-block;
    width: fit-content;
    font-size: 0.69rem;
    font-weight: 600;
    padding: 0.14rem 0.5rem;
    border-radius: 999px;
    margin-top: 0.4rem;
}}
.zo-pill.pos {{ background: {PALETTE['positive_bg']}; color: {PALETTE['positive']}; }}
.zo-pill.neg {{ background: {PALETTE['negative_bg']}; color: {PALETTE['negative']}; }}
.zo-pill.warn {{ background: {PALETTE['warning_bg']}; color: {PALETTE['warning']}; }}
.zo-pill.neu {{ background: #F1F5F9; color: {PALETTE['neutral']}; }}
.zo-pill.acc {{ background: {PALETTE['accent_soft']}; color: {PALETTE['treatment']}; }}

.zo-sec {{
    margin: 1.4rem 0 0.7rem 0;
    padding-bottom: 0.35rem;
    border-bottom: 1px solid #E2E8F0;
}}
.zo-sec-title {{
    font-size: 1.08rem;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.01em;
    margin: 0;
}}
.zo-sec-sub {{
    font-size: 0.82rem;
    color: #64748B;
    margin: 0.18rem 0 0 0;
}}

.zo-finding {{
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-left: 4px solid {PALETTE['treatment']};
    border-radius: 10px;
    padding: 0.9rem 1.05rem;
    margin-bottom: 0.65rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}}
.zo-finding.neg {{ border-left-color: {PALETTE['negative']}; }}
.zo-finding.pos {{ border-left-color: {PALETTE['positive']}; }}
.zo-finding.warn {{ border-left-color: {PALETTE['warning']}; }}
.zo-finding-title {{
    font-size: 0.87rem;
    font-weight: 700;
    color: #0F172A;
    margin-bottom: 0.25rem;
}}
.zo-finding-body {{
    font-size: 0.82rem;
    color: #334155;
    line-height: 1.48;
}}

.zo-filter-bar {{
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 0.5rem 0.9rem;
    margin-bottom: 0.9rem;
    font-size: 0.79rem;
    color: #475569;
    line-height: 1.8;
}}
.zo-filter-chip {{
    display: inline-block;
    background: #EEF2FF;
    color: #3730A3;
    font-weight: 600;
    border-radius: 6px;
    padding: 0.1rem 0.48rem;
    margin-right: 0.35rem;
    font-size: 0.74rem;
}}

.zo-insight {{
    font-size: 0.80rem;
    color: #334155;
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-left: 3px solid #6366F1;
    padding: 0.5rem 0.8rem;
    border-radius: 0 8px 8px 0;
    margin-top: 0.2rem;
    margin-bottom: 0.8rem;
    line-height: 1.45;
}}
.zo-callout {{
    font-size: 0.82rem;
    color: #78350F;
    background: #FFFBEB;
    border: 1px solid #FDE68A;
    border-left: 4px solid #D97706;
    padding: 0.65rem 0.95rem;
    border-radius: 0 10px 10px 0;
    margin: 0.55rem 0 0.85rem 0;
    line-height: 1.48;
}}
.zo-verdict {{
    display: inline-block;
    font-size: 0.70rem;
    font-weight: 700;
    padding: 0.14rem 0.5rem;
    border-radius: 999px;
    margin-left: 0.35rem;
    vertical-align: middle;
}}
.zo-verdict.sig {{ background: #ECFDF5; color: #059669; border: 1px solid #A7F3D0; }}
.zo-verdict.nosig {{ background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; }}
.zo-verdict.neg {{ background: #FEF2F2; color: #DC2626; border: 1px solid #FECACA; }}

.zo-brand {{
    padding: 0.2rem 0 0.7rem 0;
}}
.zo-brand-title {{
    font-size: 1.25rem;
    font-weight: 800;
    color: #FFFFFF !important;
    letter-spacing: -0.02em;
    line-height: 1.15;
}}
.zo-brand-sub {{
    font-size: 0.70rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #A5B4FC !important;
    font-weight: 700;
    margin-top: 0.2rem;
}}
.zo-src-badge {{
    display: inline-block;
    font-size: 0.68rem;
    font-weight: 600;
    padding: 0.16rem 0.55rem;
    border-radius: 999px;
    background: rgba(16, 185, 129, 0.18);
    color: #6EE7B7 !important;
    border: 1px solid rgba(16, 185, 129, 0.35);
    margin-top: 0.45rem;
}}

footer {{ visibility: hidden; }}

@media (max-width: 768px) {{
    [data-testid="stMainBlockContainer"], .block-container {{
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }}
    .zo-hero-title {{ font-size: 1.22rem; }}
    .zo-kpi-val {{ font-size: 1.3rem; }}
}}
</style>"""
    st.markdown(css, unsafe_allow_html=True)


def render_hero(kicker: str, title: str, subtitle: str) -> None:
    markup = (
        f'<div class="zo-hero">'
        f'<div class="zo-hero-kicker">{html.escape(kicker)}</div>'
        f'<div class="zo-hero-title">{html.escape(title)}</div>'
        f'<div class="zo-hero-sub">{html.escape(subtitle)}</div>'
        f'</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_section(title: str, subtitle: str = "") -> None:
    sub_html = f'<div class="zo-sec-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    markup = f'<div class="zo-sec"><div class="zo-sec-title">{html.escape(title)}</div>{sub_html}</div>'
    st.markdown(markup, unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value: str,
    sub: str = "",
    badge: str = "",
    badge_tone: str = "neu",
    value_tone: str = "",
    tooltip: str = "",
) -> None:
    info_html = f'<span class="zo-kpi-info" title="{html.escape(tooltip)}">&#9432;</span>' if tooltip else ""
    badge_html = f'<div class="zo-pill {badge_tone}">{html.escape(badge)}</div>' if badge else ""
    sub_html = f'<div class="zo-kpi-sub">{html.escape(sub)}</div>' if sub else ""
    # Single-line HTML prevents CommonMark from ever treating nested divs as code blocks
    markup = (
        f'<div class="zo-kpi" title="{html.escape(tooltip)}">'
        f'<div><div class="zo-kpi-top"><span class="zo-kpi-label">{html.escape(label)}</span>{info_html}</div>'
        f'<div class="zo-kpi-val {value_tone}">{html.escape(value)}</div>'
        f'{badge_html}</div>'
        f'{sub_html}</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_finding_card(title: str, body: str, tone: str = "") -> None:
    markup = (
        f'<div class="zo-finding {tone}">'
        f'<div class="zo-finding-title">{html.escape(title)}</div>'
        f'<div class="zo-finding-body">{body}</div>'
        f'</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_insight(text: str) -> None:
    st.markdown(f'<div class="zo-insight"><b>Insight:</b> {text}</div>', unsafe_allow_html=True)


def render_callout(text: str) -> None:
    st.markdown(f'<div class="zo-callout">{text}</div>', unsafe_allow_html=True)


def render_download_csv(df: pd.DataFrame, label: str, filename: str, key: str) -> None:
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label=label,
        data=csv_bytes,
        file_name=filename,
        mime="text/csv",
        key=key,
    )
