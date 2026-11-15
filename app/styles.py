"""
TraceX Sentinel 2.0 — Enterprise Banking Design System & Theme Styles.
Provides cohesive CSS styling and Plotly dark theme configurations.
"""

from typing import Any, Dict
from app.config import COLORS


ENTERPRISE_CSS = f"""
<style>
    /* Google Fonts import: Inter */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    /* Global page adjustments */
    html, body, [class*="css"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        color: {COLORS['text_primary']};
    }}

    .stApp {{
        background-color: {COLORS['bg_main']};
    }}

    /* Main container padding */
    .block-container {{
        padding-top: 2rem;
        padding-bottom: 3rem;
        padding-left: 2.5rem;
        padding-right: 2.5rem;
        max-width: 1400px;
    }}

    /* Sidebar Styling */
    [data-testid="stSidebar"] {{
        background-color: {COLORS['bg_surface']};
        border-right: 1px solid {COLORS['border_subtle']};
    }}

    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{
        font-size: 0.95rem;
    }}

    /* Brand Header in Sidebar */
    .brand-container {{
        padding: 1rem 0.5rem 1.5rem 0.5rem;
        border-bottom: 1px solid {COLORS['border_subtle']};
        margin-bottom: 1.5rem;
    }}

    .brand-title {{
        font-size: 1.25rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: {COLORS['text_primary']};
        display: flex;
        align-items: center;
        gap: 0.5rem;
        margin: 0;
    }}

    .brand-subtitle {{
        font-size: 0.72rem;
        color: {COLORS['accent_cyan']};
        letter-spacing: 0.08em;
        text-transform: uppercase;
        font-weight: 600;
        margin-top: 0.25rem;
    }}

    /* Connection Status Pill in Sidebar */
    .status-pill {{
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.25rem 0.6rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 500;
        background-color: rgba(6, 182, 212, 0.1);
        border: 1px solid rgba(6, 182, 212, 0.25);
        color: {COLORS['accent_cyan']};
        margin-top: 0.75rem;
    }}

    .status-dot {{
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background-color: {COLORS['risk_low']};
        box-shadow: 0 0 8px {COLORS['risk_low']};
    }}

    .status-dot-offline {{
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background-color: {COLORS['risk_critical']};
        box-shadow: 0 0 8px {COLORS['risk_critical']};
    }}

    /* Executive KPI Metric Cards */
    .kpi-card {{
        background: {COLORS['bg_card']};
        border: 1px solid {COLORS['border_subtle']};
        border-radius: 8px;
        padding: 1.2rem 1.4rem;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
        position: relative;
        overflow: hidden;
    }}

    .kpi-card:hover {{
        border-color: {COLORS['border_medium']};
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    }}

    .kpi-title {{
        font-size: 0.78rem;
        font-weight: 600;
        color: {COLORS['text_muted']};
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 0.35rem;
    }}

    .kpi-value {{
        font-size: 1.85rem;
        font-weight: 700;
        color: {COLORS['text_primary']};
        line-height: 1.1;
        letter-spacing: -0.02em;
    }}

    .kpi-subtitle {{
        font-size: 0.75rem;
        color: {COLORS['text_secondary']};
        margin-top: 0.4rem;
    }}

    .kpi-stripe {{
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 2px;
    }}

    /* Section Headers */
    .page-header {{
        margin-bottom: 1.75rem;
        border-bottom: 1px solid {COLORS['border_subtle']};
        padding-bottom: 1rem;
    }}

    .page-title {{
        font-size: 1.6rem;
        font-weight: 700;
        color: {COLORS['text_primary']};
        letter-spacing: -0.02em;
        margin: 0;
    }}

    .page-desc {{
        font-size: 0.88rem;
        color: {COLORS['text_secondary']};
        margin-top: 0.3rem;
    }}

    /* Content Cards */
    .content-box {{
        background-color: {COLORS['bg_card']};
        border: 1px solid {COLORS['border_subtle']};
        border-radius: 8px;
        padding: 1.5rem;
        margin-bottom: 1.5rem;
    }}

    .box-title {{
        font-size: 1rem;
        font-weight: 600;
        color: {COLORS['text_primary']};
        margin-bottom: 1rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
    }}

    /* Badges */
    .badge {{
        display: inline-block;
        padding: 0.2rem 0.55rem;
        border-radius: 4px;
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.03em;
        text-transform: uppercase;
        font-family: 'JetBrains Mono', monospace;
    }}

    .badge-critical {{
        background-color: rgba(239, 68, 68, 0.15);
        color: {COLORS['risk_critical']};
        border: 1px solid rgba(239, 68, 68, 0.35);
    }}

    .badge-high {{
        background-color: rgba(249, 115, 22, 0.15);
        color: {COLORS['risk_high']};
        border: 1px solid rgba(249, 115, 22, 0.35);
    }}

    .badge-medium {{
        background-color: rgba(245, 158, 11, 0.15);
        color: {COLORS['risk_medium']};
        border: 1px solid rgba(245, 158, 11, 0.35);
    }}

    .badge-low {{
        background-color: rgba(16, 185, 129, 0.15);
        color: {COLORS['risk_low']};
        border: 1px solid rgba(16, 185, 129, 0.35);
    }}

    .badge-pending {{
        background-color: rgba(245, 158, 11, 0.15);
        color: {COLORS['status_pending']};
        border: 1px solid rgba(245, 158, 11, 0.35);
    }}

    .badge-escalated {{
        background-color: rgba(239, 68, 68, 0.15);
        color: {COLORS['status_escalated']};
        border: 1px solid rgba(239, 68, 68, 0.35);
    }}

    .badge-reviewed {{
        background-color: rgba(6, 182, 212, 0.15);
        color: {COLORS['status_reviewed']};
        border: 1px solid rgba(6, 182, 212, 0.35);
    }}

    .badge-dismissed {{
        background-color: rgba(100, 116, 139, 0.15);
        color: {COLORS['status_dismissed']};
        border: 1px solid rgba(100, 116, 139, 0.35);
    }}

    /* Monospace IDs */
    .id-mono {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.82rem;
        color: {COLORS['accent_cyan']};
        background: rgba(6, 182, 212, 0.08);
        padding: 0.1rem 0.35rem;
        border-radius: 3px;
    }}

    /* Streamlit Tables / Dataframes */
    [data-testid="stDataFrame"] {{
        background-color: {COLORS['bg_card']};
        border: 1px solid {COLORS['border_subtle']};
        border-radius: 8px;
    }}

    /* Custom Streamlit Button Styling */
    div.stButton > button {{
        background-color: {COLORS['bg_surface']};
        color: {COLORS['text_primary']};
        border: 1px solid {COLORS['border_medium']};
        border-radius: 6px;
        font-weight: 500;
        font-size: 0.85rem;
        padding: 0.45rem 1rem;
        transition: all 0.2s ease;
    }}

    div.stButton > button:hover {{
        background-color: {COLORS['bg_hover']};
        border-color: {COLORS['accent_cyan']};
        color: {COLORS['accent_cyan']};
    }}

    div.stButton > button[kind="primary"] {{
        background-color: #0E7490 !important;
        border-color: #06B6D4 !important;
        color: #FFFFFF !important;
    }}

    div.stButton > button[kind="primary"]:hover {{
        background-color: #0891B2 !important;
        border-color: #22D3EE !important;
    }}

    /* Form Inputs */
    .stTextInput input, .stNumberInput input, .stSelectbox select {{
        background-color: {COLORS['bg_surface']} !important;
        color: {COLORS['text_primary']} !important;
        border: 1px solid {COLORS['border_medium']} !important;
        border-radius: 6px !important;
    }}
</style>
"""


def get_plotly_layout(title: str = "", height: int = 350) -> Dict[str, Any]:
    """Generates a cohesive Plotly dark layout conforming to the enterprise banking theme."""
    return {
        "title": {
            "text": title,
            "font": {"family": "Inter, sans-serif", "size": 14, "color": COLORS["text_primary"]},
            "x": 0.02,
            "y": 0.95,
        },
        "paper_bgcolor": COLORS["bg_card"],
        "plot_bgcolor": COLORS["bg_card"],
        "height": height,
        "margin": {"l": 40, "r": 30, "t": 45, "b": 40},
        "font": {"family": "Inter, sans-serif", "color": COLORS["text_secondary"], "size": 11},
        "xaxis": {
            "gridcolor": COLORS["border_subtle"],
            "linecolor": COLORS["border_subtle"],
            "zerolinecolor": COLORS["border_subtle"],
            "tickfont": {"color": COLORS["text_muted"]},
        },
        "yaxis": {
            "gridcolor": COLORS["border_subtle"],
            "linecolor": COLORS["border_subtle"],
            "zerolinecolor": COLORS["border_subtle"],
            "tickfont": {"color": COLORS["text_muted"]},
        },
        "legend": {
            "font": {"color": COLORS["text_secondary"], "size": 11},
            "bgcolor": "rgba(0,0,0,0)",
            "bordercolor": "rgba(0,0,0,0)",
        },
        "hoverlabel": {
            "bgcolor": COLORS["bg_surface"],
            "bordercolor": COLORS["border_medium"],
            "font": {"family": "Inter, sans-serif", "color": COLORS["text_primary"], "size": 12},
        },
    }

