"""Reusable Plotly layout & theme helper so every chart shares one visual identity."""

from __future__ import annotations

import plotly.graph_objects as go
from dashboard.config import PALETTE


FONT_STACK = "'Inter', 'Noto Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif"


def style_fig(
    fig: go.Figure,
    title: str,
    subtitle: str = "",
    height: int = 360,
    x_title: str = "",
    y_title: str = "",
    legend_horizontal: bool = True,
    margin_top: int = 68,
) -> go.Figure:
    """Apply consistent typography, gridlines, margins, and crisp tooltips."""
    title_html = f"<b>{title}</b>"
    if subtitle:
        title_html += f"<br><span style='font-size:11.5px;color:#64748B;font-weight:400'>{subtitle}</span>"

    fig.update_layout(
        title=dict(text=title_html, x=0.01, y=0.96, xanchor="left", font=dict(size=14, color=PALETTE["navy"], family=FONT_STACK)),
        height=height,
        margin=dict(l=52, r=24, t=margin_top, b=46),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family=FONT_STACK, size=12, color=PALETTE["navy"]),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#0F172A", bordercolor="#0F172A", font=dict(color="#FFFFFF", size=12)),
        xaxis=dict(
            title=dict(text=x_title, font=dict(size=11.5, color=PALETTE["muted"])),
            gridcolor="#F1F5F9",
            linecolor="#E2E8F0",
            tickfont=dict(size=11, color=PALETTE["muted"]),
            zeroline=False,
        ),
        yaxis=dict(
            title=dict(text=y_title, font=dict(size=11.5, color=PALETTE["muted"])),
            gridcolor="#EEF2F6",
            linecolor="rgba(0,0,0,0)",
            tickfont=dict(size=11, color=PALETTE["muted"]),
            zerolinecolor="#CBD5E1",
        ),
        legend=dict(
            orientation="h" if legend_horizontal else "v",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=11, color=PALETTE["neutral"]),
            title=None,
        ),
    )
    return fig


def show_chart(fig: go.Figure, key: str | None = None) -> None:
    """Render a Plotly figure cleanly with minimal toolbar clutter."""
    import streamlit as st_mod
    st_mod.plotly_chart(
        fig,
        width="stretch",
        config={"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"]},
        key=key,
    )
