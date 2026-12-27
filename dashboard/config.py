"""Design tokens, semantic palette, and formatting helpers for Zippto Night Owl BI."""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Brand & Semantic Palette
# ---------------------------------------------------------------------------
PALETTE = {
    "navy": "#0F172A",          # Sidebar / hero / primary text
    "navy_soft": "#1E293B",     # Secondary dark surface
    "bg": "#F4F6FA",            # App canvas
    "card": "#FFFFFF",          # Card surface
    "border": "#E2E8F0",        # Hairline border
    "muted": "#64748B",         # Secondary text / captions
    "muted_light": "#94A3B8",   # Axis ticks / subtle labels
    # Semantic colors (purposeful, restrained)
    "positive": "#059669",      # Emerald — favourable / profitable
    "positive_bg": "#ECFDF5",
    "negative": "#DC2626",      # Rose-red — loss / unfavourable
    "negative_bg": "#FEF2F2",
    "warning": "#D97706",       # Amber — caution / fixed-cost drag
    "warning_bg": "#FFFBEB",
    "neutral": "#475569",       # Neutral slate
    # Analytical series
    "night": "#3730A3",         # Deep indigo — Night (00-03 IST)
    "day": "#0284C7",           # Crisp sky-blue — Day (06-23 IST)
    "treatment": "#4F46E5",     # Vibrant indigo — free_delivery
    "control": "#64748B",       # Cool slate — control
    "accent_soft": "#EEF2FF",
    "teal": "#0D9488",
}

CITY_COLORS = {
    "Bengaluru": "#4F46E5",
    "Mumbai": "#0284C7",
    "Gurugram": "#D97706",
    "Hyderabad": "#0D9488",
}

HOUR_BAND_ORDER = [
    "00-03 Night",
    "06-11 Morning",
    "12-16 Afternoon",
    "17-21 Evening",
    "22-23 Late Evening",
]

ALL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]


# ---------------------------------------------------------------------------
# Formatting Helpers (Indian numbering / INR / percentages)
# ---------------------------------------------------------------------------
def fmt_inr(val: float | None, decimals: int = 0, signed: bool = False) -> str:
    """Format INR values cleanly with ₹ symbol."""
    if val is None or (isinstance(val, float) and val != val):
        return "—"
    sign = ""
    if val < 0:
        sign = "−"
    elif signed and val > 0:
        sign = "+"
    abs_v = abs(float(val))
    return f"{sign}₹{abs_v:,.{decimals}f}"


def fmt_inr_compact(val: float | None, signed: bool = False) -> str:
    """Format large INR figures concisely (K, L, Cr) for KPI cards & charts."""
    if val is None or (isinstance(val, float) and val != val):
        return "—"
    sign = ""
    if val < 0:
        sign = "−"
    elif signed and val > 0:
        sign = "+"
    a = abs(float(val))
    if a >= 1e7:
        return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sign}₹{a / 1e5:.2f} L"
    if a >= 1e3:
        return f"{sign}₹{a / 1e3:.1f}K"
    return f"{sign}₹{a:.2f}"


def fmt_int(val: float | int | None) -> str:
    if val is None or (isinstance(val, float) and val != val):
        return "—"
    return f"{int(round(val)):,}"


def fmt_pct(val: float | None, decimals: int = 2, signed: bool = False) -> str:
    if val is None or (isinstance(val, float) and val != val):
        return "—"
    fmt_s = f"+.{decimals}f" if signed else f".{decimals}f"
    return f"{float(val):{fmt_s}}%".replace("-", "−")
