"""
TraceX Sentinel 2.0 — KPI Metric Card Components.
Renders consistent, compact financial command-centre metric tiles.
"""

from typing import Optional
from app.config import COLORS


def render_kpi_card(
    title: str,
    value: str | int | float,
    subtitle: str = "",
    stripe_color: Optional[str] = None,
) -> str:
    """
    Renders an enterprise KPI tile with dark slate styling and an optional accent stripe.
    """
    stripe_html = ""
    if stripe_color:
        stripe_html = f'<div class="kpi-stripe" style="background-color: {stripe_color};"></div>'
    
    sub_html = f'<div class="kpi-subtitle">{subtitle}</div>' if subtitle else ""

    return f"""
    <div class="kpi-card">
        {stripe_html}
        <div class="kpi-title">{title}</div>
        <div class="kpi-value">{value}</div>
        {sub_html}
    </div>
    """

