"""
TraceX Sentinel 2.0 — Executive Risk Overview.
Serves as an executive risk-monitoring command centre displaying live operational
metrics, alert distributions, transaction activity trends, and prioritized alerts.
"""

from datetime import datetime, timezone
import pandas as pd
import streamlit as st

from app.api_client import TraceXAPIClient
from app.components.badges import render_risk_badge, render_status_badge
from app.components.charts import (
    create_risk_distribution_chart,
    create_status_distribution_chart,
    create_timeline_chart,
)
from app.components.metrics import render_kpi_card
from app.config import COLORS


def render_overview_page(api: TraceXAPIClient):
    # Header Banner
    now_str = datetime.now(timezone.utc).strftime("%d %B %Y | %H:%M UTC")
    health = api.check_health()
    
    st.markdown(
        f"""
        <div class="page-header" style="display:flex; justify-content:space-between; align-items:flex-end;">
            <div>
                <h1 class="page-title">Executive Risk Overview</h1>
                <div class="page-desc">TraceX Sentinel 2.0 &bull; Enterprise AML Intelligence & Operations Command</div>
            </div>
            <div style="text-align:right;">
                <div style="font-size:0.8rem; color:{COLORS['text_muted']};">Reporting Window</div>
                <div style="font-size:0.88rem; font-weight:600; color:{COLORS['text_primary']};">{now_str}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Backend Connection Notification if offline
    if not health["online"]:
        st.error(
            f"⚠️ **Backend Service Offline**: Unable to connect to TraceX Sentinel API at `{api.base_url}`. "
            f"Please ensure FastAPI is running (`python -m uvicorn backend.main:app --port 8000`)."
        )
        return

    # Fetch live operational data from backend
    with st.spinner("Retrieving operational metrics from TraceX Sentinel backend..."):
        tx_res = api.list_transactions(skip=0, limit=100)
        alerts_res = api.list_alerts(skip=0, limit=100)

    transactions = tx_res.get("data", []) if tx_res["success"] else []
    alerts = alerts_res.get("data", []) if alerts_res["success"] else []

    total_tx = len(transactions)
    total_alerts = len(alerts)
    pending_alerts = sum(1 for a in alerts if a.get("review_status") == "PENDING")
    high_critical_alerts = sum(1 for a in alerts if a.get("risk_category") in ("CRITICAL", "HIGH"))

    # ─── KPI Section ─────────────────────────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.markdown(
            render_kpi_card(
                title="Monitored Transactions",
                value=f"{total_tx:,}",
                subtitle="Live database sample",
                stripe_color=COLORS["accent_cyan"],
            ),
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            render_kpi_card(
                title="Total Generated Alerts",
                value=f"{total_alerts:,}",
                subtitle="Exceeding alert threshold",
                stripe_color=COLORS["risk_high"],
            ),
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            render_kpi_card(
                title="Pending Triage Queue",
                value=f"{pending_alerts:,}",
                subtitle="Awaiting compliance review",
                stripe_color=COLORS["status_pending"],
            ),
            unsafe_allow_html=True,
        )

    with col4:
        st.markdown(
            render_kpi_card(
                title="High / Critical Alerts",
                value=f"{high_critical_alerts:,}",
                subtitle="Immediate action required",
                stripe_color=COLORS["risk_critical"],
            ),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 1.25rem;'></div>", unsafe_allow_html=True)

    # ─── Visual Analytics Section ─────────────────────────────────────────────
    chart_col1, chart_col2 = st.columns(2)

    # Risk Distribution Donut
    category_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for a in alerts:
        cat = (a.get("risk_category") or "LOW").upper()
        if cat in category_counts:
            category_counts[cat] += 1

    # Status Distribution Bar
    status_counts = {"PENDING": 0, "ESCALATED": 0, "REVIEWED": 0, "DISMISSED": 0}
    for a in alerts:
        st_val = (a.get("review_status") or "PENDING").upper()
        if st_val in status_counts:
            status_counts[st_val] += 1

    with chart_col1:
        fig_risk = create_risk_distribution_chart(category_counts)
        st.plotly_chart(fig_risk, use_container_width=True, config={"displayModeBar": False})

    with chart_col2:
        fig_status = create_status_distribution_chart(status_counts)
        st.plotly_chart(fig_status, use_container_width=True, config={"displayModeBar": False})

    # Activity Timeline
    fig_timeline = create_timeline_chart(transactions, title="Transaction Activity Timeline (Live Stream)")
    st.plotly_chart(fig_timeline, use_container_width=True, config={"displayModeBar": False})

    # ─── Recent High-Priority Alerts Table ─────────────────────────────────────
    st.markdown(
        f"""
        <div class="box-title" style="margin-top: 1rem;">
            <span>Prioritized Alert Triage Queue</span>
            <span style="font-size:0.8rem; font-weight:normal; color:{COLORS['text_muted']};">Showing recent high-risk alerts</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not alerts:
        st.info("No AML alerts recorded in the system. Monitor incoming transactions via Transaction Monitoring.")
        return

    # Filter high-priority alerts first
    sorted_alerts = sorted(
        alerts,
        key=lambda x: (
            0 if x.get("risk_category") == "CRITICAL" else (1 if x.get("risk_category") == "HIGH" else 2),
            -float(x.get("risk_score", 0.0)),
        ),
    )[:8]

    table_data = []
    for a in sorted_alerts:
        ts = str(a.get("timestamp", ""))[:19].replace("T", " ")
        score_val = float(a.get("risk_score", 0.0))
        table_data.append({
            "Alert ID": a.get("alert_id"),
            "Transaction ID": a.get("transaction_id"),
            "Classification": a.get("risk_category"),
            "Risk Score": f"{score_val:.4f}",
            "Timestamp": ts,
            "Investigation Status": a.get("review_status"),
        })

    df_display = pd.DataFrame(table_data)
    st.dataframe(
        df_display,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Alert ID": st.column_config.TextColumn("Alert ID", width="medium"),
            "Transaction ID": st.column_config.TextColumn("Transaction ID", width="medium"),
            "Classification": st.column_config.TextColumn("Risk Classification", width="small"),
            "Risk Score": st.column_config.TextColumn("Risk Score", width="small"),
            "Timestamp": st.column_config.TextColumn("Created Time (UTC)", width="medium"),
            "Investigation Status": st.column_config.TextColumn("Status", width="small"),
        },
    )

    # Operational Footnote
    st.markdown(
        f"""
        <div style="margin-top: 1.5rem; padding: 0.85rem 1.2rem; background: {COLORS['bg_surface']}; 
                    border: 1px solid {COLORS['border_subtle']}; border-radius: 6px; font-size: 0.78rem; 
                    color: {COLORS['text_muted']}; line-height: 1.5;">
            <strong style="color: {COLORS['text_secondary']};">Operational Data Integrity Notice:</strong> 
            The metrics above reflect actual live records from PostgreSQL (<code style="color:{COLORS['accent_cyan']};">tracex_sentinel</code>). 
            Risk scoring thresholds are validated strictly out-of-time. An alert indicates elevated behavioral suspicion and triggers compliance review; 
            it does not constitute confirmation of illicit activity.
        </div>
        """,
        unsafe_allow_html=True,
    )

