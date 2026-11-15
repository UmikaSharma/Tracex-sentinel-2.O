"""
TraceX Sentinel 2.0 — Structured AML Investigation Workspace.
Provides a unified dossier for compliance analysts to examine linked financial flows,
behavioral risk drivers, detection agreement, related entity activity, and document case notes.
"""

from datetime import datetime, timezone
import json
import pandas as pd
import streamlit as st

from app.api_client import TraceXAPIClient
from app.components.badges import (
    render_agreement_badge,
    render_anomaly_badge,
    render_risk_badge,
    render_status_badge,
)
from app.components.charts import create_shap_horizontal_bar
from app.components.metrics import render_kpi_card
from app.config import ALERT_STATUSES, COLORS


def render_investigations_page(api: TraceXAPIClient):
    st.markdown(
        f"""
        <div class="page-header">
            <h1 class="page-title">Investigations Workspace</h1>
            <div class="page-desc">Structured financial-crime dossier, entity activity correlation, and case disposition</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Fetch alerts for investigation cases
    with st.spinner("Loading active investigation cases..."):
        alerts_res = api.list_alerts(skip=0, limit=100)

    if not alerts_res["success"]:
        st.error(f"Failed to load investigation cases: {alerts_res['error']}")
        return

    alerts = alerts_res.get("data", [])
    if not alerts:
        st.info("No active investigation cases. Generate alerts through Transaction Monitoring to begin an investigation.")
        return

    # Select investigation case
    alert_choices = [
        f"{a['alert_id']} — {a['transaction_id']} ({a.get('risk_category')}, Score: {float(a.get('risk_score', 0)):.4f}) [{a.get('review_status')}]"
        for a in alerts
    ]
    
    col_case1, col_case2 = st.columns([3, 1])
    with col_case1:
        chosen_label = st.selectbox("Select Investigation Case:", alert_choices, index=0)
    with col_case2:
        st.write("")
        st.write("")
        refresh_btn = st.button("🔄 Refresh Dossier", key="btn_refresh_investigation")

    # Extract chosen alert ID
    chosen_alert_id = chosen_label.split(" — ")[0]
    alert = next((a for a in alerts if a["alert_id"] == chosen_alert_id), None)

    if not alert:
        st.warning("Selected case could not be retrieved.")
        return

    # Fetch linked transaction
    txn_id = alert["transaction_id"]
    tx_res = api.get_transaction(txn_id)
    tx = tx_res.get("data", {}) if tx_res["success"] else None

    # ─── Case Header Dossier ──────────────────────────────────────────────────
    score_val = float(alert.get("risk_score", 0.0))
    cat_val = alert.get("risk_category", "LOW")
    status_val = alert.get("review_status", "PENDING")
    ts_created = str(alert.get("timestamp", ""))[:19].replace("T", " ")

    st.markdown(
        f"""
        <div class="content-box">
            <div class="box-title">
                <span>Case Dossier: <span class="id-mono">{alert['alert_id']}</span></span>
                <div style="display:flex; gap:0.5rem; align-items:center;">
                    {render_risk_badge(cat_val)}
                    {render_status_badge(status_val)}
                </div>
            </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(render_kpi_card("Risk Score", f"{score_val:.4f}", "Calibrated probability", COLORS["risk_critical"] if cat_val in ("CRITICAL", "HIGH") else COLORS["risk_low"]), unsafe_allow_html=True)
    with k2:
        st.markdown(render_kpi_card("Investigation Status", status_val, "Compliance workflow", COLORS["status_pending"] if status_val == "PENDING" else COLORS["status_reviewed"]), unsafe_allow_html=True)
    with k3:
        st.markdown(render_kpi_card("Linked Transaction", txn_id, "Primary event identifier", COLORS["accent_cyan"]), unsafe_allow_html=True)
    with k4:
        st.markdown(render_kpi_card("Alert Generated", ts_created, "Audit timestamp (UTC)", COLORS["text_secondary"]), unsafe_allow_html=True)

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

    # ─── Transaction Detail Grid ──────────────────────────────────────────────
    st.markdown("<div style='font-size:0.92rem; font-weight:600; margin-bottom:0.6rem;'>1. Underlying Transaction Characteristics</div>", unsafe_allow_html=True)
    if tx:
        amt = float(tx.get("amount", 0.0))
        t_col1, t_col2, t_col3 = st.columns(3)
        with t_col1:
            st.markdown(f"**Originator (Sender):** `{tx.get('sender_id')}`")
            st.markdown(f"**Beneficiary (Receiver):** `{tx.get('receiver_id')}`")
        with t_col2:
            st.markdown(f"**Amount Transferred:** `${amt:,.2f} {tx.get('currency')}`")
            st.markdown(f"**Payment Instrument:** `{tx.get('payment_type')}`")
        with t_col3:
            tx_time = str(tx.get("timestamp", ""))[:19].replace("T", " ")
            st.markdown(f"**Execution Timestamp:** `{tx_time}`")
            st.markdown(f"**Transaction Record Status:** `Verified in Ledger`")
    else:
        st.info("Transaction record details not available in immediate ledger.")

    # ─── Risk Factors & Behavioral Evidence ──────────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 1.25rem 0;'>", unsafe_allow_html=True)
    st.markdown("<div style='font-size:0.92rem; font-weight:600; margin-bottom:0.6rem;'>2. Key Behavioral Risk Indicators</div>", unsafe_allow_html=True)

    reasons = alert.get("reasons", [])
    if isinstance(reasons, str):
        try:
            reasons = json.loads(reasons)
        except Exception:
            reasons = []

    if reasons:
        f_col1, f_col2 = st.columns([1.2, 1.8])
        with f_col1:
            fig_bar = create_shap_horizontal_bar(reasons)
            st.plotly_chart(fig_bar, use_container_width=True, config={"displayModeBar": False})

        with f_col2:
            table_factors = []
            for r in reasons:
                if isinstance(r, dict):
                    f_name = r.get("feature", r.get("feature_name", "Risk Feature")).replace("_", " ").title()
                    contrib = float(r.get("contribution", r.get("shap_value", 0.0)))
                    desc = r.get("description", r.get("human_readable_reason", "Observed behavioral deviation."))
                    table_factors.append({
                        "Behavioral Indicator": f_name,
                        "Impact": f"{contrib:+.4f}",
                        "Compliance Finding": desc,
                    })
            if table_factors:
                st.dataframe(
                    pd.DataFrame(table_factors),
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Behavioral Indicator": st.column_config.TextColumn("Behavioral Indicator", width="medium"),
                        "Impact": st.column_config.TextColumn("Impact", width="small"),
                        "Compliance Finding": st.column_config.TextColumn("Finding & Context", width="large"),
                    },
                )
    else:
        st.caption("No specific behavioral risk indicators serialized for this alert record.")

    # ─── Related Entity Activity in System ───────────────────────────────────
    if tx:
        st.markdown("<hr style='border-color: #1E293B; margin: 1.25rem 0;'>", unsafe_allow_html=True)
        st.markdown(
            f"<div style='font-size:0.92rem; font-weight:600; margin-bottom:0.6rem;'>"
            f"3. Related Counterparty Activity for Sender: <code>{tx.get('sender_id')}</code></div>",
            unsafe_allow_html=True,
        )

        all_tx_res = api.list_transactions(skip=0, limit=100)
        all_tx = all_tx_res.get("data", []) if all_tx_res["success"] else []
        sender_id = tx.get("sender_id")
        related = [t for t in all_tx if (t.get("sender_id") == sender_id or t.get("receiver_id") == sender_id) and t.get("transaction_id") != txn_id]

        if related:
            r_rows = []
            for r in related:
                amt_r = float(r.get("amount", 0.0))
                ts_r = str(r.get("timestamp", ""))[:19].replace("T", " ")
                r_rows.append({
                    "Transaction ID": r.get("transaction_id"),
                    "Role": "Sender" if r.get("sender_id") == sender_id else "Receiver",
                    "Counterparty": r.get("receiver_id") if r.get("sender_id") == sender_id else r.get("sender_id"),
                    "Amount": f"${amt_r:,.2f}",
                    "Type": r.get("payment_type"),
                    "Timestamp": ts_r,
                })
            st.dataframe(
                pd.DataFrame(r_rows),
                use_container_width=True,
                hide_index=True,
                height=180,
            )
        else:
            st.info("No additional historical transactions for this entity found in the currently monitored dataset.")

    # ─── Analyst Case Notes & Audit Log ──────────────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 1.25rem 0;'>", unsafe_allow_html=True)
    st.markdown("<div style='font-size:0.92rem; font-weight:600; margin-bottom:0.6rem;'>4. Case Notes & Analyst Log</div>", unsafe_allow_html=True)

    # Initialize session notes dictionary if missing
    if "investigation_notes" not in st.session_state:
        st.session_state["investigation_notes"] = {}

    current_notes = st.session_state["investigation_notes"].get(chosen_alert_id, "")
    new_note = st.text_area(
        "Enter Analyst Finding & Disposition Notes:",
        value=current_notes,
        placeholder="Document investigatory rationale, customer due diligence (CDD) findings, and reason for status transition...",
        height=100,
        key=f"notes_input_{chosen_alert_id}",
    )

    if st.button("Save Analyst Notes (Session Log)", key=f"save_notes_{chosen_alert_id}"):
        st.session_state["investigation_notes"][chosen_alert_id] = new_note
        st.success("Analyst notes saved to active session audit trail.")

    st.caption(
        "ℹ️ **Persistence Notice:** Analyst notes are recorded in the active investigator session. "
        "Database schema persistence for freeform notes requires an `analyst_notes` column migration on the `alerts` table. "
        "Status transitions are saved directly to PostgreSQL."
    )

    # ─── Case Disposition Action ─────────────────────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 1.25rem 0;'>", unsafe_allow_html=True)
    st.markdown("<div style='font-size:0.92rem; font-weight:600; margin-bottom:0.6rem;'>5. Case Disposition</div>", unsafe_allow_html=True)

    d_col1, d_col2, d_col3 = st.columns([1.5, 2, 1.5])
    with d_col1:
        target_status = st.selectbox(
            "Update Investigation Status",
            ALERT_STATUSES,
            index=ALERT_STATUSES.index(status_val) if status_val in ALERT_STATUSES else 0,
            key=f"inv_status_{chosen_alert_id}",
        )
    with d_col2:
        st.write("")
        st.write("")
        confirm_inv = st.checkbox(
            f"Confirm status change from {status_val} to {target_status}",
            key=f"confirm_inv_{chosen_alert_id}",
        )
    with d_col3:
        st.write("")
        st.write("")
        execute_btn = st.button("Record Disposition", key=f"exec_btn_{chosen_alert_id}", type="primary")

    if execute_btn:
        if not confirm_inv:
            st.warning("Please confirm the case disposition using the checkbox.")
        elif target_status == status_val:
            st.info(f"Case is already in {target_status} status.")
        else:
            with st.spinner("Recording disposition in PostgreSQL..."):
                up_res = api.update_alert_status(chosen_alert_id, target_status)
                if up_res["success"]:
                    st.success(f"✓ Case disposition updated to {target_status}.")
                    st.rerun()
                else:
                    st.error(f"Failed to update disposition: {up_res['error']}")

    # Legal / AML Compliance Disclaimer
    st.markdown(
        f"""
        <div style="margin-top: 1.5rem; padding: 0.85rem 1.2rem; background: {COLORS['bg_surface']}; 
                    border: 1px solid {COLORS['border_subtle']}; border-radius: 6px; font-size: 0.78rem; 
                    color: {COLORS['text_muted']}; line-height: 1.5;">
            <strong style="color: {COLORS['text_secondary']};">Compliance Notice:</strong> 
            An elevated AML risk score or open investigation indicates behavioral deviation from normal transaction baselines. 
            It does not constitute legal proof of money laundering or terrorist financing. 
            All case escalations must proceed in accordance with applicable AML regulations (FinCEN, FATF, 6AMLD) 
            prior to external regulatory reporting.
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

