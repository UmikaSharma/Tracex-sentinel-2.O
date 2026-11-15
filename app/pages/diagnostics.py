"""
TraceX Sentinel 2.0 — Restricted System & Model Diagnostics.
ADMINISTRATIVE ONLY: Isolated from regular compliance analyst workflows.
Displays backend service health and historical validation benchmarks.
"""

import json
from pathlib import Path
import pandas as pd
import streamlit as st

from app.api_client import TraceXAPIClient
from app.config import COLORS


def render_diagnostics_page(api: TraceXAPIClient):
    st.markdown(
        f"""
        <div class="page-header">
            <h1 class="page-title">System & Detection Fleet Diagnostics</h1>
            <div class="page-desc" style="color:{COLORS['risk_high']};">
                🔒 RESTRICTED ADMINISTRATIVE CONSOLE &bull; Machine Learning & Infrastructure Diagnostics Only
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.warning(
        "⚠️ **Restricted View:** This page contains internal architectural and benchmark diagnostics. "
        "It is strictly separated from the compliance analyst workflow in accordance with model governance policies."
    )

    # ─── System Health & Service Status ───────────────────────────────────────
    st.markdown("<div class='box-title'>1. Backend Service & Infrastructure Health</div>", unsafe_allow_html=True)
    health = api.check_health()
    h1, h2, h3 = st.columns(3)
    with h1:
        st.markdown(f"**API Status:** `{'ONLINE' if health['online'] else 'OFFLINE'}`")
        st.markdown(f"**API Base URL:** `{api.base_url}`")
    with h2:
        st.markdown(f"**Database Status:** `{health.get('db_status', 'UNKNOWN').upper()}`")
        st.markdown(f"**Application Version:** `{health.get('version', '2.0.0')}`")
    with h3:
        if health["online"]:
            st.success("All core services operating normally.")
        else:
            st.error(f"Service Error: {health.get('error')}")

    # ─── Historical Model Benchmark Leaderboard ──────────────────────────────
    st.markdown("<hr style='border-color: #1E293B; margin: 1.5rem 0;'>", unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="box-title">
            <span>2. Historical Detection Fleet Benchmark (HI-Small Out-of-Time Test Set)</span>
            <span style="font-size:0.75rem; color:{COLORS['text_muted']};">Evaluated on N=209,437 test records (Illlicit P=1,097)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    metrics_path = Path(__file__).resolve().parent.parent.parent / "artifacts" / "metrics" / "ensemble_comparison.json"
    if metrics_path.exists():
        try:
            with open(metrics_path, "r", encoding="utf-8") as f:
                metrics_data = json.load(f)

            table_rows = []
            for name, m in metrics_data.items():
                clean_name = name.replace("_", " ").title()
                table_rows.append({
                    "Architecture": clean_name,
                    "PR-AUC": f"{float(m.get('pr_auc', 0)):.4f}",
                    "ROC-AUC": f"{float(m.get('roc_auc', 0)):.4f}",
                    "Recall": f"{float(m.get('recall', 0))*100:.2f}%",
                    "Precision": f"{float(m.get('precision', 0))*100:.2f}%",
                    "F1-Score": f"{float(m.get('f1_score', 0)):.4f}",
                    "Alerts (Test)": f"{int(m.get('alerts_generated', 0)):,}",
                    "FP Burden (FP/TP)": f"{float(m.get('false_positive_burden', 0)):.2f}",
                })

            df_bench = pd.DataFrame(table_rows).sort_values("PR-AUC", ascending=False)
            st.dataframe(
                df_bench,
                use_container_width=True,
                hide_index=True,
            )
        except Exception as e:
            st.error(f"Error loading benchmark metrics: {e}")
    else:
        st.info("Historical benchmark metrics file not found under `artifacts/metrics/`.")

    st.markdown(
        f"""
        <div style="margin-top: 1.5rem; padding: 0.85rem 1.2rem; background: {COLORS['bg_surface']}; 
                    border: 1px solid {COLORS['border_subtle']}; border-radius: 6px; font-size: 0.78rem; 
                    color: {COLORS['text_muted']}; line-height: 1.5;">
            <strong style="color: {COLORS['text_secondary']};">Model Governance Note:</strong> 
            These figures represent static benchmark metrics computed on historical out-of-time test partitions. 
            They serve strictly for auditability and model validation, and do not represent live operational accuracy.
        </div>
        """,
        unsafe_allow_html=True,
    )

