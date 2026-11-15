"""
TraceX Sentinel 2.0 — Badge & Tag Components.
Generates HTML badges for AML risk classifications, review statuses, and consensus levels.
"""

from app.config import COLORS


def render_risk_badge(category: str) -> str:
    """Returns styled HTML badge for AML risk category."""
    cat = (category or "LOW").upper()
    css_class = {
        "CRITICAL": "badge-critical",
        "HIGH": "badge-high",
        "MEDIUM": "badge-medium",
        "LOW": "badge-low",
    }.get(cat, "badge-low")
    return f'<span class="badge {css_class}">{cat}</span>'


def render_status_badge(status: str) -> str:
    """Returns styled HTML badge for alert investigation status."""
    st = (status or "PENDING").upper()
    css_class = {
        "PENDING": "badge-pending",
        "ESCALATED": "badge-escalated",
        "REVIEWED": "badge-reviewed",
        "DISMISSED": "badge-dismissed",
    }.get(st, "badge-pending")
    return f'<span class="badge {css_class}">{st}</span>'


def render_agreement_badge(level: str, divergence_score: float = None) -> str:
    """
    Returns styled HTML badge for detection agreement.
    Transforms backend consensus levels into plain business terminology:
    - STRONG_CONSENSUS -> 'Strong Agreement'
    - MODERATE_AGREEMENT -> 'Partial Agreement'
    - DIVERGENT -> 'Divergent Assessment'
    """
    lvl = (level or "DIVERGENT").upper()
    if "STRONG" in lvl:
        label = "Strong Agreement"
        color = COLORS["consensus_strong"]
        bg = "rgba(16, 185, 129, 0.12)"
        border = "rgba(16, 185, 129, 0.3)"
    elif "MODERATE" in lvl or "PARTIAL" in lvl:
        label = "Partial Agreement"
        color = COLORS["consensus_moderate"]
        bg = "rgba(6, 182, 212, 0.12)"
        border = "rgba(6, 182, 212, 0.3)"
    else:
        label = "Divergent Assessment"
        color = COLORS["consensus_divergent"]
        bg = "rgba(245, 158, 11, 0.12)"
        border = "rgba(245, 158, 11, 0.3)"

    div_text = f" (σ={divergence_score:.3f})" if divergence_score is not None else ""
    return (
        f'<span style="display:inline-block; padding: 0.25rem 0.65rem; border-radius: 4px; '
        f'font-size: 0.78rem; font-weight: 600; background:{bg}; color:{color}; '
        f'border: 1px solid {border}; font-family: Inter, sans-serif;">'
        f'{label}{div_text}</span>'
    )


def render_anomaly_badge(is_anomaly: bool, status_str: str = "NORMAL") -> str:
    """
    Returns styled HTML badge for unusual activity.
    Completely isolated from AML supervised risk probability.
    """
    if is_anomaly:
        return (
            f'<span style="display:inline-block; padding: 0.25rem 0.65rem; border-radius: 4px; '
            f'font-size: 0.78rem; font-weight: 600; background:rgba(239, 68, 68, 0.12); '
            f'color:{COLORS["risk_critical"]}; border: 1px solid rgba(239, 68, 68, 0.3);">'
            f'⚠️ Unusual Activity Detected ({status_str})</span>'
        )
    return (
        f'<span style="display:inline-block; padding: 0.25rem 0.65rem; border-radius: 4px; '
        f'font-size: 0.78rem; font-weight: 600; background:rgba(16, 185, 129, 0.12); '
        f'color:{COLORS["risk_low"]}; border: 1px solid rgba(16, 185, 129, 0.3);">'
        f'✓ No Significant Unusual Activity</span>'
    )

