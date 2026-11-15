"""
TraceX Sentinel 2.0 — Transaction Monitoring & Real-Time AML Scoring Workspace.
Provides transaction discovery, search & filtering, detailed dossier inspection,
and on-demand AML risk scoring with explainability and consensus diagnostics.
"""

from datetime import datetime, timezone
from decimal import Decimal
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
from app.config import COLORS, CURRENCIES, PAYMENT_TYPES


def render_monitoring_page(api: TraceXAPIClient):
    st.markdown(
        f"""
        <div class="page-header">
            <h1 class="page-title">Transaction Monitoring</h1>
            <div class="page-desc">Real-time financial flow surveillance, behavioral analysis, and automated AML scoring</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Fetch live transaction feed
    with st.spinner("Loading monitored transactions..."):
        res = api.list_transactions(skip=0, limit=100)

    if not res["success"]:
        st.error(f"Error fetching transactions: {res['error']}")
        return

    raw_txns = res.get("data", [])
    if not raw_txns:
        st.info("No transaction records found in the database. Use the simulator below to submit a transaction.")
        return

    # ─── Search and Filter Bar ───────────────────────────────────────────────
    with st.expander("🔍 Search & Filter Transactions", expanded=True):
        col_s1, col_s2, col_s3, col_s4 = st.columns([2, 1.5, 1.5, 1.5])
        with col_s1:
            search_query = st.text_input("Search Transaction or Account ID", placeholder="e.g. TXN-HIS-00100 or 8000EBD30")
        with col_s2:
            selected_payment = st.selectbox("Payment Type", ["ALL"] + PAYMENT_TYPES)
        with col_s3:
            min_amount = st.number_input("Min Amount ($)", min_value=0.0, value=0.0, step=500.0)
        with col_s4:
            max_amount = st.number_input("Max Amount ($)", min_value=0.0, value=1_000_000.0, step=5000.0)

    # Filter records
    filtered = []
    for t in raw_txns:
        tx_id = str(t.get("transaction_id", ""))
        sender = str(t.get("sender_id", ""))
        receiver = str(t.get("receiver_id", ""))
        amt = float(t.get("amount", 0.0))
        pmt = str(t.get("payment_type", ""))

        if search_query:
            q = search_query.strip().lower()
            if q not in tx_id.lower() and q not in sender.lower() and q not in receiver.lower():
                continue

        if selected_payment != "ALL" and pmt.lower() != selected_payment.lower():
            continue

        if amt < min_amount or (max_amount > 0 and amt > max_amount):
            continue

        filtered.append(t)

    st.markdown(
        f"<div style='font-size:0.85rem; color:{COLORS['text_muted']}; margin-bottom:0.75rem;'>"
        f"Displaying <b>{len(filtered)}</b> matching transactions of {len(raw_txns)} total records</div>",
        unsafe_allow_html=True,
    )

    # Table formatting
    table_rows = []
    for t in filtered:
        amt = float(t.get("amount", 0.0))
        ts = str(t.get("timestamp", ""))[:19].replace("T", " ")
        table_rows.append({
            "Transaction ID": t.get("transaction_id"),
            "Sender Account": t.get("sender_id"),
            "Receiver Account": t.get("receiver_id"),
            "Amount": f"${amt:,.2f}",
            "Currency": t.get("currency"),
            "Format": t.get("payment_type"),
            "Timestamp (UTC)": ts,
        })

    df_view = pd.DataFrame(table_rows)

    # Display transaction selection
    selected_idx = 0
    if not df_view.empty:
        st.dataframe(
            df_view,
            use_container_width=True,
            hide_index=True,
            height=280,
            column_config={
                "Transaction ID": st.column_config.TextColumn("Transaction ID", width="medium"),
                "Sender Account": st.column_config.TextColumn("Sender Account", width="medium"),
                "Receiver Account": st.column_config.TextColumn("Receiver Account", width="medium"),
                "Amount": st.column_config.TextColumn("Amount", width="small"),
                "Currency": st.column_config.TextColumn("Currency", width="small"),
                "Format": st.column_config.TextColumn("Payment Type", width="small"),
                "Timestamp (UTC)": st.column_config.TextColumn("Timestamp (UTC)", width="medium"),
            },
        )

        # Selection dropdown for inspection
        tx_options = [r["transaction_id"] for r in filtered]
        chosen_tx_id = st.selectbox("Select Transaction to Inspect & Score:", tx_options, index=0)
        selected_tx = next((t for t in filtered if t["transaction_id"] == chosen_tx_id), None)
    else:
        st.warning("No transactions match the selected filters.")
        selected_tx = None

    # ─── Transaction Detail & Live AML Scoring Inspector ──────────────────────
    if selected_tx:
        st.markdown("<hr style='border-color: #1E293B; margin: 1.5rem 0;'>", unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="box-title">
                <span>Transaction Inspector: <span class="id-mono">{selected_tx['transaction_id']}</span></span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        col_d1, col_d2, col_d3, col_d4 = st.columns(4)
        amt_val = float(selected_tx.get("amount", 0.0))
        with col_d1:
            st.markdown(f"**Sender Account:** `{selected_tx.get('sender_id')}`")
            st.markdown(f"**Receiver Account:** `{selected_tx.get('receiver_id')}`")
        with col_d2:
            st.markdown(f"**Amount:** `${amt_val:,.2f} {selected_tx.get('currency')}`")
            st.markdown(f"**Payment Type:** `{selected_tx.get('payment_type')}`")
        with col_d3:
            ts_clean = str(selected_tx.get("timestamp", ""))[:19].replace("T", " ")
            st.markdown(f"**Transaction Time:** `{ts_clean}`")
            st.markdown(f"**System Status:** `Recorded`")
        with col_d4:
            st.write("")
            score_btn = st.button("⚡ Run Real-Time AML Scoring", key="btn_score_selected", type="primary")

        # Session state to hold scoring result across reruns
        score_state_key = f"score_result_{selected_tx['transaction_id']}"

        if score_btn:
            with st.spinner("Evaluating transaction across multi-model detection fleet..."):
                payload = {
                    "transaction_id": selected_tx["transaction_id"],
                    "sender_id": selected_tx["sender_id"],
                    "receiver_id": selected_tx["receiver_id"],
                    "amount": float(selected_tx["amount"]),
                    "currency": selected_tx["currency"],
                    "timestamp": selected_tx["timestamp"],
                    "payment_type": selected_tx["payment_type"],
                }
                score_res = api.score_transaction(payload)
                if score_res["success"]:
                    st.session_state[score_state_key] = score_res["data"]
                    st.success("AML Risk Assessment generated successfully.")
                else:
                    st.error(f"Scoring failed: {score_res['error']}")

        # Render Unified Risk Assessment if available in session state
        if score_state_key in st.session_state:
            result = st.session_state[score_state_key]
            _render_unified_risk_assessment(result)

    # ─── Manual Transaction Scoring Simulator ────────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 2rem 0 1rem 0;'>", unsafe_allow_html=True)
    with st.expander("🛠️ Interactive AML Scoring Simulator (Ad-Hoc Testing)", expanded=False):
        st.markdown(
            "Test hypothetical or external transactions directly through the live multi-model scoring engine. "
            "Explanations and risk factors are derived using genuine mathematical TreeSHAP."
        )

        with st.form("adhoc_score_form"):
            c_f1, c_f2, c_f3 = st.columns(3)
            with c_f1:
                f_tx_id = st.text_input("Transaction ID", value=f"TXN-SIM-{datetime.now().strftime('%M%S')}")
                f_sender = st.text_input("Sender Account", value="8000EBD30")
                f_receiver = st.text_input("Receiver Account", value="8000F5340")
            with c_f2:
                f_amount = st.number_input("Amount", min_value=1.0, value=75000.0, step=1000.0)
                f_currency = st.selectbox("Currency", CURRENCIES, index=0)
                f_format = st.selectbox("Payment Type", PAYMENT_TYPES, index=5)  # Wire
            with c_f3:
                f_velocity_24h = st.number_input("Prior 24h Sender Velocity", min_value=0, value=14, step=1)
                f_vol_24h = st.number_input("Prior 24h Sender Volume ($)", min_value=0.0, value=120000.0, step=5000.0)
                f_submit = st.form_submit_button("Score Simulated Transaction", type="primary")

            if f_submit:
                with st.spinner("Scoring simulated transaction..."):
                    sim_payload = {
                        "transaction_id": f_tx_id,
                        "sender_id": f_sender,
                        "receiver_id": f_receiver,
                        "amount": f_amount,
                        "currency": f_currency,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "payment_type": f_format,
                        "sender_tx_count_24h": int(f_velocity_24h),
                        "sender_vol_sum_24h": float(f_vol_24h),
                    }
                    sim_res = api.score_transaction(sim_payload)
                    if sim_res["success"]:
                        st.session_state["adhoc_sim_result"] = sim_res["data"]
                    else:
                        st.error(f"Simulation scoring error: {sim_res['error']}")

        if "adhoc_sim_result" in st.session_state:
            _render_unified_risk_assessment(st.session_state["adhoc_sim_result"])


def _render_unified_risk_assessment(result: dict):
    """
    Renders the unified business-facing risk assessment.
    STRICT COMPLIANCE:
    - Never displays internal algorithm names (Random Forest, XGBoost, LightGBM, etc.).
    - Presents overall risk score, risk classification, and alert status.
    - Displays detection agreement and unusual activity in clear business terminology.
    """
    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="content-box">
            <div class="box-title">
                <span>Unified AML Risk Assessment</span>
                <span>{render_risk_badge(result.get('risk_category', 'LOW'))}</span>
            </div>
        """,
        unsafe_allow_html=True,
    )

    r_score = float(result.get("risk_score", 0.0))
    threshold = float(result.get("alert_threshold", 0.1259))
    triggered = result.get("alert_triggered", False)
    alert_id = result.get("alert_id")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            render_kpi_card(
                title="Overall Risk Score",
                value=f"{r_score:.4f}",
                subtitle=f"Alert Threshold: {threshold:.4f}",
                stripe_color=COLORS["risk_critical"] if triggered else COLORS["risk_low"],
            ),
            unsafe_allow_html=True,
        )

    with c2:
        st.markdown(
            render_kpi_card(
                title="Risk Classification",
                value=result.get("risk_category", "LOW"),
                subtitle="Calibrated severity tier",
                stripe_color=COLORS["risk_critical"] if triggered else COLORS["risk_low"],
            ),
            unsafe_allow_html=True,
        )

    with c3:
        alert_str = "TRIGGERED" if triggered else "CLEARED"
        st.markdown(
            render_kpi_card(
                title="Compliance Alert",
                value=alert_str,
                subtitle=f"ID: {alert_id}" if alert_id else "Under threshold",
                stripe_color=COLORS["risk_critical"] if triggered else COLORS["risk_low"],
            ),
            unsafe_allow_html=True,
        )

    with c4:
        consensus = result.get("consensus", {}) or {}
        agr_level = consensus.get("agreement_level", "DIVERGENT")
        div_score = consensus.get("divergence_score", 0.0)
        st.markdown(
            render_kpi_card(
                title="Detection Agreement",
                value=agr_level.replace("_", " ").title(),
                subtitle=f"Divergence: σ={div_score:.3f}",
                stripe_color=COLORS["consensus_strong"] if "STRONG" in agr_level else COLORS["consensus_divergent"],
            ),
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

    # ─── Detection Agreement & Unusual Activity Cards ────────────────────────
    diag_col1, diag_col2 = st.columns(2)

    with diag_col1:
        st.markdown(
            f"""
            <div style="background:{COLORS['bg_surface']}; border:1px solid {COLORS['border_subtle']}; 
                        border-radius:6px; padding:1rem; min-height:140px;">
                <div style="font-size:0.8rem; font-weight:600; color:{COLORS['text_muted']}; text-transform:uppercase;">
                    Detection Agreement Intelligence
                </div>
                <div style="margin:0.5rem 0;">
                    {render_agreement_badge(agr_level, div_score)}
                </div>
                <div style="font-size:0.82rem; color:{COLORS['text_secondary']}; line-height:1.4;">
                    {_explain_agreement_in_business_terms(consensus)}
                </div>
                <div style="font-size:0.72rem; color:{COLORS['text_muted']}; margin-top:0.4rem; font-style:italic;">
                    * Detection agreement reflects inter-model alignment and does not constitute proof of guilt or innocence.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with diag_col2:
        anomaly_data = result.get("anomaly_detection", {}) or {}
        is_ano = anomaly_data.get("is_anomaly", False)
        ano_stat = anomaly_data.get("anomaly_status", "NORMAL")
        st.markdown(
            f"""
            <div style="background:{COLORS['bg_surface']}; border:1px solid {COLORS['border_subtle']}; 
                        border-radius:6px; padding:1rem; min-height:140px;">
                <div style="font-size:0.8rem; font-weight:600; color:{COLORS['text_muted']}; text-transform:uppercase;">
                    Unusual Activity & Geometric Novelty
                </div>
                <div style="margin:0.5rem 0;">
                    {render_anomaly_badge(is_ano, ano_stat)}
                </div>
                <div style="font-size:0.82rem; color:{COLORS['text_secondary']}; line-height:1.4;">
                    {"High-dimensional topological isolation detected. This transaction deviates significantly from historical baseline transaction structures." if is_ano else "Geometric transaction profile is consistent with observed historical distributions."}
                </div>
                <div style="font-size:0.72rem; color:{COLORS['text_muted']}; margin-top:0.4rem; font-style:italic;">
                    * Unsupervised novelty is evaluated orthogonally and never conflated with AML illicit probability.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ─── Risk Factors / Explainability ───────────────────────────────────────
    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
    st.markdown(
        f"""
        <div style="font-size:0.92rem; font-weight:600; color:{COLORS['text_primary']}; margin-bottom:0.75rem;">
            Key Behavioral Risk Indicators (TreeSHAP Mathematical Attribution)
        </div>
        """,
        unsafe_allow_html=True,
    )

    top_factors = result.get("top_risk_factors", [])
    if top_factors:
        f_col1, f_col2 = st.columns([1.2, 1.8])
        with f_col1:
            fig_shap = create_shap_horizontal_bar(top_factors)
            st.plotly_chart(fig_shap, use_container_width=True, config={"displayModeBar": False})

        with f_col2:
            factor_rows = []
            for f in top_factors:
                feat = f.get("feature", "N/A").replace("_", " ").title()
                contrib = float(f.get("contribution", 0.0))
                factor_rows.append({
                    "Risk Indicator": feat,
                    "Impact (SHAP)": f"{contrib:+.4f}",
                    "Attribution Reason": f.get("description", "Significant feature impact"),
                })
            st.dataframe(
                pd.DataFrame(factor_rows),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Risk Indicator": st.column_config.TextColumn("Risk Indicator", width="medium"),
                    "Impact (SHAP)": st.column_config.TextColumn("Impact", width="small"),
                    "Attribution Reason": st.column_config.TextColumn("Behavioral Finding", width="large"),
                },
            )
    else:
        st.info("No elevated risk indicators flagged for this transaction.")

    st.markdown("</div>", unsafe_allow_html=True)


def _explain_agreement_in_business_terms(consensus: dict) -> str:
    """Translates consensus metadata into plain business compliance prose."""
    level = consensus.get("agreement_level", "")
    alerting = consensus.get("models_alerting", 0)
    total = consensus.get("total_models", 5)

    if "STRONG" in level:
        return f"All independent detection components uniformly agree on this risk determination ({alerting}/{total} alerted)."
    elif "MODERATE" in level or "PARTIAL" in level:
        return f"Detection components demonstrate moderate alignment. {alerting} of {total} components flagged elevated risk."
    else:
        return f"Detection components present divergent assessments ({alerting}/{total} components alerted). Priority human review is recommended to resolve behavioral ambiguity."

