"""
TraceX Sentinel 2.0 — Alert Management & Compliance Review Queue.
Enables AML compliance analysts to triage, review, escalate, or dismiss
persisted financial-crime alerts with full auditability and confirmation safeguards.
"""

from datetime import datetime
import json
import pandas as pd
import streamlit as st

from app.api_client import TraceXAPIClient
from app.components.badges import render_risk_badge, render_status_badge
from app.components.charts import create_shap_horizontal_bar
from app.components.metrics import render_kpi_card
from app.config import ALERT_STATUSES, COLORS, RISK_CATEGORIES


def render_alerts_page(api: TraceXAPIClient):
    st.markdown(
        f"""
        <div class="page-header">
            <h1 class="page-title">Alert Management & Review Queue</h1>
            <div class="page-desc">Compliance triage queue for evaluating and dispositioning flagged AML transactions</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Fetch alerts from backend
    with st.spinner("Retrieving alert queue from TraceX Sentinel backend..."):
        res = api.list_alerts(skip=0, limit=100)

    if not res["success"]:
        st.error(f"Failed to load alerts: {res['error']}")
        return

    all_alerts = res.get("data", [])
    if not all_alerts:
        st.info("No compliance alerts currently logged in PostgreSQL. Run transaction scoring to generate alerts.")
        return

    # ─── Queue Summary Tiles ──────────────────────────────────────────────────
    total_count = len(all_alerts)
    pending_count = sum(1 for a in all_alerts if a.get("review_status") == "PENDING")
    escalated_count = sum(1 for a in all_alerts if a.get("review_status") == "ESCALATED")
    reviewed_count = sum(1 for a in all_alerts if a.get("review_status") == "REVIEWED")
    dismissed_count = sum(1 for a in all_alerts if a.get("review_status") == "DISMISSED")

    kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
    with kpi1:
        st.markdown(render_kpi_card("Total Alerts", total_count, "All logged records", COLORS["text_secondary"]), unsafe_allow_html=True)
    with kpi2:
        st.markdown(render_kpi_card("Pending Triage", pending_count, "Awaiting initial review", COLORS["status_pending"]), unsafe_allow_html=True)
    with kpi3:
        st.markdown(render_kpi_card("Escalated Cases", escalated_count, "High-priority investigation", COLORS["status_escalated"]), unsafe_allow_html=True)
    with kpi4:
        st.markdown(render_kpi_card("Reviewed", reviewed_count, "Analysis completed", COLORS["status_reviewed"]), unsafe_allow_html=True)
    with kpi5:
        st.markdown(render_kpi_card("Dismissed", dismissed_count, "False positive / cleared", COLORS["status_dismissed"]), unsafe_allow_html=True)

    st.markdown("<div style='height: 1.25rem;'></div>", unsafe_allow_html=True)

    # ─── Filters Bar ──────────────────────────────────────────────────────────
    with st.expander("🔍 Filter Alert Queue", expanded=True):
        f_col1, f_col2, f_col3 = st.columns([1.5, 1.5, 2])
        with f_col1:
            status_filter = st.selectbox("Workflow Status", ["ALL"] + ALERT_STATUSES, index=0)
        with f_col2:
            risk_filter = st.selectbox("Risk Classification", ["ALL"] + RISK_CATEGORIES, index=0)
        with f_col3:
            min_score_filter = st.slider("Minimum Risk Score", min_value=0.0, max_value=1.0, value=0.0, step=0.01)

    filtered_alerts = []
    for a in all_alerts:
        st_val = (a.get("review_status") or "PENDING").upper()
        cat_val = (a.get("risk_category") or "LOW").upper()
        score_val = float(a.get("risk_score", 0.0))

        if status_filter != "ALL" and st_val != status_filter:
            continue
        if risk_filter != "ALL" and cat_val != risk_filter:
            continue
        if score_val < min_score_filter:
            continue

        filtered_alerts.append(a)

    st.markdown(
        f"<div style='font-size:0.85rem; color:{COLORS['text_muted']}; margin-bottom:0.75rem;'>"
        f"Displaying <b>{len(filtered_alerts)}</b> of {total_count} alerts</div>",
        unsafe_allow_html=True,
    )

    if not filtered_alerts:
        st.warning("No alerts match the chosen filters.")
        return

    # ─── Alert Queue Table ────────────────────────────────────────────────────
    table_rows = []
    for a in filtered_alerts:
        score = float(a.get("risk_score", 0.0))
        ts = str(a.get("timestamp", ""))[:19].replace("T", " ")
        table_rows.append({
            "Alert ID": a.get("alert_id"),
            "Transaction ID": a.get("transaction_id"),
            "Classification": a.get("risk_category"),
            "Risk Score": f"{score:.4f}",
            "Created Time (UTC)": ts,
            "Current Status": a.get("review_status"),
        })

    df_alerts = pd.DataFrame(table_rows)
    st.dataframe(
        df_alerts,
        use_container_width=True,
        hide_index=True,
        height=260,
        column_config={
            "Alert ID": st.column_config.TextColumn("Alert ID", width="medium"),
            "Transaction ID": st.column_config.TextColumn("Transaction ID", width="medium"),
            "Classification": st.column_config.TextColumn("Risk Classification", width="small"),
            "Risk Score": st.column_config.TextColumn("Risk Score", width="small"),
            "Created Time (UTC)": st.column_config.TextColumn("Timestamp", width="medium"),
            "Current Status": st.column_config.TextColumn("Status", width="small"),
        },
    )

    # ─── Alert Detail & Review Panel ──────────────────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 1.5rem 0;'>", unsafe_allow_html=True)
    
    alert_ids = [a["alert_id"] for a in filtered_alerts]
    selected_alert_id = st.selectbox("Select Alert for Detailed Compliance Review:", alert_ids, index=0)
    selected_alert = next((a for a in filtered_alerts if a["alert_id"] == selected_alert_id), None)

    if selected_alert:
        _render_alert_review_dossier(api, selected_alert)


def _render_alert_review_dossier(api: TraceXAPIClient, alert: dict):
    """Renders the comprehensive alert review dossier and handles status transitions."""
    alert_id = alert["alert_id"]
    txn_id = alert["transaction_id"]
    current_status = alert.get("review_status", "PENDING")
    risk_cat = alert.get("risk_category", "LOW")
    score_val = float(alert.get("risk_score", 0.0))

    st.markdown(
        f"""
        <div class="content-box">
            <div class="box-title">
                <span>Alert Dossier: <span class="id-mono">{alert_id}</span></span>
                <div style="display:flex; gap:0.5rem; align-items:center;">
                    {render_risk_badge(risk_cat)}
                    {render_status_badge(current_status)}
                </div>
            </div>
        """,
        unsafe_allow_html=True,
    )

    # Fetch underlying transaction from API
    tx_res = api.get_transaction(txn_id)
    tx_data = tx_res.get("data", {}) if tx_res["success"] else None

    col_t1, col_t2 = st.columns([1.5, 1])

    with col_t1:
        st.markdown(f"**Linked Transaction:** `{txn_id}`")
        if tx_data:
            amt = float(tx_data.get("amount", 0.0))
            ts = str(tx_data.get("timestamp", ""))[:19].replace("T", " ")
            st.markdown(
                f"- **Flow:** `{tx_data.get('sender_id')}` &rarr; `{tx_data.get('receiver_id')}`\n"
                f"- **Amount:** `${amt:,.2f} {tx_data.get('currency')}`\n"
                f"- **Payment Format:** `{tx_data.get('payment_type')}`\n"
                f"- **Transaction Timestamp:** `{ts}`"
            )
        else:
            st.caption("Transaction details unavailable or archived.")

    with col_t2:
        st.markdown(f"**Primary Risk Score:** `{score_val:.4f}`")
        alert_ts = str(alert.get("timestamp", ""))[:19].replace("T", " ")
        st.markdown(f"**Alert Timestamp:** `{alert_ts}`")
        st.markdown(f"**Engine Classification:** `{risk_cat}`")

    # Risk Indicators from alert.reasons
    reasons = alert.get("reasons", [])
    if isinstance(reasons, str):
        try:
            reasons = json.loads(reasons)
        except Exception:
            reasons = []

    if reasons:
        st.markdown("<hr style='border-color: #1E293B; margin: 1rem 0;'>", unsafe_allow_html=True)
        st.markdown("<div style='font-size:0.9rem; font-weight:600; margin-bottom:0.5rem;'>Flagged Risk Indicators</div>", unsafe_allow_html=True)
        
        factor_items = []
        for r in reasons:
            if isinstance(r, dict):
                f_name = r.get("feature", r.get("feature_name", "Risk Indicator")).replace("_", " ").title()
                contrib = r.get("contribution", r.get("shap_value", 0.0))
                desc = r.get("description", r.get("human_readable_reason", "Elevated behavioral pattern observed."))
                factor_items.append({"Indicator": f_name, "Impact": f"{float(contrib):+.4f}", "Finding": desc})

        if factor_items:
            st.dataframe(
                pd.DataFrame(factor_items),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Indicator": st.column_config.TextColumn("Risk Indicator", width="medium"),
                    "Impact": st.column_config.TextColumn("SHAP Impact", width="small"),
                    "Finding": st.column_config.TextColumn("Attribution Finding", width="large"),
                },
            )

    # ─── Status Transition Action Center ─────────────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 1.25rem 0;'>", unsafe_allow_html=True)
    st.markdown(
        "<div style='font-size:0.92rem; font-weight:600; margin-bottom:0.5rem;'>Analyst Disposition & Status Transition</div>",
        unsafe_allow_html=True,
    )

    action_col1, action_col2, action_col3 = st.columns([1.5, 2, 1.5])
    with action_col1:
        new_status = st.selectbox(
            "Target Workflow Status",
            ALERT_STATUSES,
            index=ALERT_STATUSES.index(current_status) if current_status in ALERT_STATUSES else 0,
            key=f"status_select_{alert_id}",
        )
    with action_col2:
        st.write("")
        st.write("")
        confirm_check = st.checkbox(
            f"Confirm transitioning alert {alert_id} from {current_status} to {new_status}",
            key=f"confirm_check_{alert_id}",
        )
    with action_col3:
        st.write("")
        st.write("")
        apply_btn = st.button("Apply Status Change", key=f"apply_{alert_id}", type="primary")

    if apply_btn:
        if not confirm_check:
            st.warning("Please check the confirmation box before executing a consequential status transition.")
        elif new_status == current_status:
            st.info(f"Alert is already in {new_status} status.")
        else:
            with st.spinner(f"Updating alert status to {new_status}..."):
                update_res = api.update_alert_status(alert_id, new_status)
                if update_res["success"]:
                    st.success(f"✓ Alert {alert_id} successfully updated to {new_status}.")
                    st.rerun()
                else:
                    st.error(f"Status update failed: {update_res['error']}")

    st.markdown("</div>", unsafe_allow_html=True)

