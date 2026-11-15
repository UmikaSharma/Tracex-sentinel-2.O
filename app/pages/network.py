"""
TraceX Sentinel 2.0 — Network Intelligence & Counterparty Flow Analysis.
Visualizes transaction relationships, high-degree entity hubs, and money flows
using genuine database transactions with interactive NetworkX and Plotly graph analytics.
"""

from typing import Dict, List, Optional
import pandas as pd
import streamlit as st

from app.api_client import TraceXAPIClient
from app.components.charts import create_network_graph
from app.components.metrics import render_kpi_card
from app.config import COLORS


def render_network_page(api: TraceXAPIClient):
    st.markdown(
        f"""
        <div class="page-header">
            <h1 class="page-title">Network Intelligence</h1>
            <div class="page-desc">Topological transaction flow surveillance, counterparty graph analysis, and entity interaction tracking</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Fetch monitored transactions
    with st.spinner("Loading transaction network data..."):
        res = api.list_transactions(skip=0, limit=100)

    if not res["success"]:
        st.error(f"Failed to load transaction network data: {res['error']}")
        return

    transactions = res.get("data", [])
    if not transactions:
        st.info("No transaction records available to build the network graph.")
        return

    # Extract all unique accounts and their network statistics
    account_stats: Dict[str, Dict] = {}
    for t in transactions:
        s = str(t.get("sender_id", ""))
        r = str(t.get("receiver_id", ""))
        amt = float(t.get("amount", 0.0))

        if s not in account_stats:
            account_stats[s] = {"sent_vol": 0.0, "recv_vol": 0.0, "sent_count": 0, "recv_count": 0, "counterparties": set()}
        account_stats[s]["sent_vol"] += amt
        account_stats[s]["sent_count"] += 1
        account_stats[s]["counterparties"].add(r)

        if r not in account_stats:
            account_stats[r] = {"sent_vol": 0.0, "recv_vol": 0.0, "sent_count": 0, "recv_count": 0, "counterparties": set()}
        account_stats[r]["recv_vol"] += amt
        account_stats[r]["recv_count"] += 1
        account_stats[r]["counterparties"].add(s)

    unique_accounts = sorted(list(account_stats.keys()))

    # ─── Account Search & Selector ───────────────────────────────────────────
    col_sel1, col_sel2 = st.columns([2, 1])
    with col_sel1:
        search_acc = st.text_input("Search Account by ID", placeholder="e.g. 8000EBD30")
    with col_sel2:
        # Pre-select high-volume hub account by default
        hub_account = max(unique_accounts, key=lambda a: account_stats[a]["sent_count"] + account_stats[a]["recv_count"]) if unique_accounts else ""
        selected_account = st.selectbox(
            "Select Focal Account to Inspect:",
            unique_accounts,
            index=unique_accounts.index(search_acc) if search_acc in unique_accounts else (unique_accounts.index(hub_account) if hub_account in unique_accounts else 0),
        )

    # ─── Selected Account Dossier ─────────────────────────────────────────────
    if selected_account and selected_account in account_stats:
        acc_info = account_stats[selected_account]
        outflow = acc_info["sent_vol"]
        inflow = acc_info["recv_vol"]
        net_flow = inflow - outflow
        cp_count = len(acc_info["counterparties"])

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(
                render_kpi_card("Total Outflow (Sent)", f"${outflow:,.2f}", f"{acc_info['sent_count']} outbound transactions", COLORS["accent_blue"]),
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                render_kpi_card("Total Inflow (Received)", f"${inflow:,.2f}", f"{acc_info['recv_count']} inbound transactions", COLORS["risk_low"]),
                unsafe_allow_html=True,
            )
        with k3:
            net_color = COLORS["risk_critical"] if net_flow < 0 else COLORS["risk_low"]
            st.markdown(
                render_kpi_card("Net Position", f"${net_flow:,.2f}", "Inflow minus outflow", net_color),
                unsafe_allow_html=True,
            )
        with k4:
            st.markdown(
                render_kpi_card("Connected Counterparties", f"{cp_count}", "Direct counterparties", COLORS["accent_cyan"]),
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 1.25rem;'></div>", unsafe_allow_html=True)

    # ─── Interactive Network Graph ────────────────────────────────────────────
    st.markdown(
        f"""
        <div class="box-title">
            <span>Transaction Topology & Counterparty Relationships</span>
            <span style="font-size:0.75rem; color:{COLORS['text_muted']};">Red = Selected Account | Blue = Originator | Cyan = Intermediary | Green = Beneficiary</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    fig_net = create_network_graph(transactions, selected_account=selected_account, height=480)
    st.plotly_chart(fig_net, use_container_width=True, config={"displayModeBar": True})

    # ─── Counterparty Transaction History ─────────────────────────────────────
    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="box-title">
            <span>Direct Counterparty Transaction History</span>
            <span style="font-size:0.8rem; color:{COLORS['text_muted']};">Transactions involving account: {selected_account}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Filter transactions to selected account
    linked_tx = [
        t for t in transactions
        if t.get("sender_id") == selected_account or t.get("receiver_id") == selected_account
    ]

    if linked_tx:
        history_rows = []
        for t in linked_tx:
            s_acc = t.get("sender_id")
            r_acc = t.get("receiver_id")
            amt = float(t.get("amount", 0.0))
            ts = str(t.get("timestamp", ""))[:19].replace("T", " ")
            direction = "OUTBOUND (Sent)" if s_acc == selected_account else "INBOUND (Received)"
            counterparty = r_acc if s_acc == selected_account else s_acc

            history_rows.append({
                "Transaction ID": t.get("transaction_id"),
                "Direction": direction,
                "Counterparty": counterparty,
                "Amount": f"${amt:,.2f}",
                "Currency": t.get("currency"),
                "Payment Type": t.get("payment_type"),
                "Timestamp (UTC)": ts,
            })

        df_hist = pd.DataFrame(history_rows)
        st.dataframe(
            df_hist,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Transaction ID": st.column_config.TextColumn("Transaction ID", width="medium"),
                "Direction": st.column_config.TextColumn("Direction", width="medium"),
                "Counterparty": st.column_config.TextColumn("Counterparty Account", width="medium"),
                "Amount": st.column_config.TextColumn("Amount", width="small"),
                "Currency": st.column_config.TextColumn("Currency", width="small"),
                "Payment Type": st.column_config.TextColumn("Payment Type", width="small"),
                "Timestamp (UTC)": st.column_config.TextColumn("Timestamp", width="medium"),
            },
        )
    else:
        st.info("No recorded transactions found for the selected account in the current monitored sample.")

    # ─── Data Scope & Capability Notice ──────────────────────────────────────
    st.markdown(
        f"""
        <div style="margin-top: 1.5rem; padding: 0.85rem 1.2rem; background: {COLORS['bg_surface']}; 
                    border: 1px solid {COLORS['border_subtle']}; border-radius: 6px; font-size: 0.78rem; 
                    color: {COLORS['text_muted']}; line-height: 1.5;">
            <strong style="color: {COLORS['text_secondary']};">Graph Scope & Capabilities:</strong> 
            This graph visualizes genuine 1-hop and 2-hop transaction paths derived from current PostgreSQL records. 
            Multi-hop institutional subgraph expansion across external clearing systems requires integration with an enterprise graph database (e.g. Neo4j or Amazon Neptune).
        </div>
        """,
        unsafe_allow_html=True,
    )

