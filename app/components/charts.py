"""
TraceX Sentinel 2.0 — Interactive Plotly Visualizations.
Adheres strictly to the dark financial SaaS design system.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
import pandas as pd
import plotly.graph_objects as go
import networkx as nx

from app.config import COLORS
from app.styles import get_plotly_layout


def create_risk_distribution_chart(category_counts: Dict[str, int]) -> go.Figure:
    """Plotly Donut chart displaying AML risk category distribution."""
    categories = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    values = [category_counts.get(c, 0) for c in categories]
    colors = [
        COLORS["risk_critical"],
        COLORS["risk_high"],
        COLORS["risk_medium"],
        COLORS["risk_low"],
    ]

    # Filter out zero values for clean rendering
    filtered = [(c, v, col) for c, v, col in zip(categories, values, colors) if v > 0]
    if not filtered:
        filtered = [("NO DATA", 1, COLORS["border_medium"])]

    labels, vals, cols = zip(*filtered)

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=vals,
                hole=0.62,
                marker=dict(colors=cols, line=dict(color=COLORS["bg_card"], width=2)),
                textinfo="label+value",
                hoverinfo="label+value+percent",
                textfont=dict(family="Inter, sans-serif", size=11, color="#FFFFFF"),
            )
        ]
    )

    layout = get_plotly_layout("Risk Classification Breakdown", height=280)
    layout["showlegend"] = False
    fig.update_layout(layout)
    return fig


def create_status_distribution_chart(status_counts: Dict[str, int]) -> go.Figure:
    """Plotly Bar chart displaying alert workflow status distribution."""
    statuses = ["PENDING", "ESCALATED", "REVIEWED", "DISMISSED"]
    counts = [status_counts.get(s, 0) for s in statuses]
    bar_colors = [
        COLORS["status_pending"],
        COLORS["status_escalated"],
        COLORS["status_reviewed"],
        COLORS["status_dismissed"],
    ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=statuses,
                y=counts,
                marker_color=bar_colors,
                text=counts,
                textposition="auto",
                textfont=dict(family="Inter, sans-serif", size=12, color="#FFFFFF"),
                hoverinfo="x+y",
            )
        ]
    )

    layout = get_plotly_layout("Alert Workflow Distribution", height=280)
    layout["xaxis"]["title"] = ""
    layout["yaxis"]["title"] = "Alert Count"
    fig.update_layout(layout)
    return fig


def create_timeline_chart(transactions: List[Dict[str, Any]], title: str = "Transaction Activity Trend") -> go.Figure:
    """Plotly timeline chart showing transaction volume and count over time."""
    if not transactions:
        fig = go.Figure()
        fig.update_layout(get_plotly_layout("No Transaction Data Available", height=260))
        return fig

    df = pd.DataFrame(transactions)
    if "timestamp" not in df.columns:
        fig = go.Figure()
        fig.update_layout(get_plotly_layout("Timestamp Not Available", height=260))
        return fig

    df["dt"] = pd.to_datetime(df["timestamp"], utc=True, format="mixed", errors="coerce")
    invalid_count = df["dt"].isna().sum()
    if invalid_count > 0:
        import logging
        logging.getLogger("tracex").warning(f"Coerced {invalid_count} invalid timestamps to NaT in timeline chart.")
        df = df.dropna(subset=["dt"])
    if df.empty:
        fig = go.Figure()
        fig.update_layout(get_plotly_layout("No Valid Timestamps Available", height=260))
        return fig
    df = df.sort_values("dt")
    # Group by hourly or daily bucket
    df["period"] = df["dt"].dt.floor("h")
    grouped = df.groupby("period").size().reset_index(name="count")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=grouped["period"],
            y=grouped["count"],
            mode="lines+markers",
            line=dict(color=COLORS["accent_cyan"], width=2.5),
            marker=dict(size=5, color=COLORS["accent_cyan"]),
            fill="tozeroy",
            fillcolor="rgba(6, 182, 212, 0.08)",
            name="Transactions",
            hovertemplate="Time: %{x}<br>Count: %{y}<extra></extra>",
        )
    )

    layout = get_plotly_layout(title, height=280)
    layout["xaxis"]["title"] = ""
    layout["yaxis"]["title"] = "Transaction Count"
    fig.update_layout(layout)
    return fig


def create_shap_horizontal_bar(top_risk_factors: List[Dict[str, Any]]) -> go.Figure:
    """
    Plotly horizontal bar chart of TreeSHAP risk factors.
    Negative values or mitigating factors displayed in cyan/green,
    positive values increasing AML risk displayed in crimson red.
    """
    if not top_risk_factors:
        fig = go.Figure()
        fig.update_layout(get_plotly_layout("No Risk Factor Data", height=250))
        return fig

    features = []
    contributions = []
    colors = []
    hover_texts = []

    for f in reversed(top_risk_factors[:8]):  # Top 8 factors
        feat_name = f.get("feature", "Unknown Factor").replace("_", " ").title()
        val = float(f.get("contribution", 0.0))
        features.append(feat_name)
        contributions.append(val)
        colors.append(COLORS["risk_critical"] if val >= 0 else COLORS["accent_teal"])
        hover_texts.append(f.get("description", feat_name))

    fig = go.Figure(
        data=[
            go.Bar(
                y=features,
                x=contributions,
                orientation="h",
                marker_color=colors,
                text=[f"{v:+.3f}" for v in contributions],
                textposition="auto",
                textfont=dict(family="JetBrains Mono, monospace", size=10, color="#FFFFFF"),
                hovertext=hover_texts,
                hoverinfo="text+x",
            )
        ]
    )

    layout = get_plotly_layout("Top Contributing Behavioral Indicators (SHAP Log-Odds)", height=280)
    layout["xaxis"]["title"] = "Contribution to Risk (Log-Odds Impact)"
    layout["yaxis"]["title"] = ""
    fig.update_layout(layout)
    return fig


def create_network_graph(
    transactions: List[Dict[str, Any]],
    selected_account: Optional[str] = None,
    height: int = 500,
) -> go.Figure:
    """
    Interactive 2D Network Graph using NetworkX spring layout and Plotly.
    Visualizes genuine transaction flows, counterparties, and directional paths.
    """
    if not transactions:
        fig = go.Figure()
        fig.update_layout(get_plotly_layout("No Transaction Records for Network Analysis", height=height))
        return fig

    # Build directed graph from genuine transactions
    G = nx.DiGraph()
    tx_df = pd.DataFrame(transactions)

    # Filter to transactions involving selected_account if specified
    if selected_account and selected_account.strip():
        acc = selected_account.strip()
        matched = tx_df[(tx_df["sender_id"] == acc) | (tx_df["receiver_id"] == acc)]
        if not matched.empty:
            tx_df = matched

    # Limit to top 60 transactions for clear visualization
    tx_df = tx_df.head(60)

    for _, row in tx_df.iterrows():
        s = str(row["sender_id"])
        r = str(row["receiver_id"])
        amt = float(row.get("amount", 0.0))
        tx_id = str(row.get("transaction_id", ""))
        fmt = str(row.get("payment_type", "Wire"))
        
        G.add_node(s, role="sender")
        G.add_node(r, role="receiver")
        G.add_edge(s, r, amount=amt, tx_id=tx_id, format=fmt)

    if len(G.nodes) == 0:
        fig = go.Figure()
        fig.update_layout(get_plotly_layout("No Network Connections Found", height=height))
        return fig

    # Compute node positions using deterministic spring layout
    pos = nx.spring_layout(G, seed=42, k=0.45, iterations=50)

    # Edge traces (lines with midpoints for hover)
    edge_x = []
    edge_y = []
    edge_hover_x = []
    edge_hover_y = []
    edge_hover_text = []

    for edge in G.edges(data=True):
        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])
        
        # Midpoint for hover tooltip
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        edge_hover_x.append(mx)
        edge_hover_y.append(my)
        edge_hover_text.append(
            f"Flow: {edge[0]} → {edge[1]}<br>"
            f"Amount: ${edge[2].get('amount', 0):,.2f}<br>"
            f"Type: {edge[2].get('format', 'N/A')}<br>"
            f"Txn ID: {edge[2].get('tx_id', 'N/A')}"
        )

    edge_trace = go.Scatter(
        x=edge_x,
        y=edge_y,
        line=dict(width=1.2, color="rgba(148, 163, 184, 0.3)"),
        hoverinfo="none",
        mode="lines",
    )

    edge_hover_trace = go.Scatter(
        x=edge_hover_x,
        y=edge_hover_y,
        mode="markers",
        marker=dict(size=4, color="rgba(6, 182, 212, 0.4)"),
        hoverinfo="text",
        hovertext=edge_hover_text,
    )

    # Node traces
    node_x = []
    node_y = []
    node_text = []
    node_colors = []
    node_sizes = []

    for node in G.nodes():
        x, y = pos[node]
        node_x.append(x)
        node_y.append(y)
        in_deg = G.in_degree(node)
        out_deg = G.out_degree(node)
        
        is_selected = selected_account and (node == selected_account.strip())
        
        if is_selected:
            node_colors.append(COLORS["risk_critical"])
            node_sizes.append(22)
        elif out_deg > 0 and in_deg > 0:
            node_colors.append(COLORS["accent_cyan"])  # Intermediate / Hub
            node_sizes.append(15)
        elif out_deg > 0:
            node_colors.append(COLORS["accent_blue"])  # Originator
            node_sizes.append(12)
        else:
            node_colors.append(COLORS["risk_low"])  # Ultimate Beneficiary
            node_sizes.append(12)

        node_text.append(
            f"Account: <b>{node}</b><br>"
            f"Outflow Connections: {out_deg}<br>"
            f"Inflow Connections: {in_deg}"
        )

    node_trace = go.Scatter(
        x=node_x,
        y=node_y,
        mode="markers+text",
        hoverinfo="text",
        hovertext=node_text,
        text=[n[-6:] for n in G.nodes()],  # Abbreviated account labels
        textposition="bottom center",
        textfont=dict(family="JetBrains Mono, monospace", size=9, color=COLORS["text_secondary"]),
        marker=dict(
            color=node_colors,
            size=node_sizes,
            line=dict(width=1.5, color=COLORS["bg_card"]),
        ),
    )

    fig = go.Figure(
        data=[edge_trace, edge_hover_trace, node_trace],
        layout=go.Layout(
            title={
                "text": "Transaction Counterparty Network Flow",
                "font": {"family": "Inter, sans-serif", "size": 14, "color": COLORS["text_primary"]},
                "x": 0.02,
                "y": 0.96,
            },
            showlegend=False,
            hovermode="closest",
            margin=dict(b=20, l=20, r=20, t=45),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            paper_bgcolor=COLORS["bg_card"],
            plot_bgcolor=COLORS["bg_card"],
            height=height,
        ),
    )
    return fig

