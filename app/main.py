"""
TraceX Sentinel 2.0 — Enterprise AML Intelligence & Investigation Dashboard.
Main application entry point, sidebar navigation, and master router.
"""

import sys
from pathlib import Path

# Ensure root workspace directory is in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from app.api_client import TraceXAPIClient
from app.config import APP_NAME, APP_SUBTITLE, APP_VERSION, COLORS
from app.pages.alerts import render_alerts_page
from app.pages.diagnostics import render_diagnostics_page
from app.pages.investigations import render_investigations_page
from app.pages.monitoring import render_monitoring_page
from app.pages.network import render_network_page
from app.pages.overview import render_overview_page
from app.styles import ENTERPRISE_CSS

# Configure Streamlit page settings
st.set_page_config(
    page_title=f"{APP_NAME} 2.0 — AML Intelligence",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inject dark enterprise banking CSS
st.markdown(ENTERPRISE_CSS, unsafe_allow_html=True)


def main():
    # Instantiate persistent API client
    if "api_client" not in st.session_state:
        st.session_state.api_client = TraceXAPIClient()

    api: TraceXAPIClient = st.session_state.api_client

    # Check backend connectivity
    health = api.check_health()
    is_online = health["online"]

    # ─── Sidebar Navigation & Identity ────────────────────────────────────────
    with st.sidebar:
        status_dot_class = "status-dot" if is_online else "status-dot-offline"
        status_text = "Backend Online" if is_online else "Backend Offline"

        st.markdown(
            f"""
            <div class="brand-container">
                <h2 class="brand-title">🛡️ {APP_NAME}</h2>
                <div class="brand-subtitle">{APP_SUBTITLE}</div>
                <div class="status-pill">
                    <span class="{status_dot_class}"></span>
                    <span>{status_text}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Primary analyst navigation options
        nav_options = [
            "Executive Overview",
            "Transaction Monitoring",
            "Alert Management",
            "Network Intelligence",
            "Investigations",
        ]

        st.markdown(
            f"<div style='font-size:0.75rem; font-weight:600; color:{COLORS['text_muted']}; "
            f"text-transform:uppercase; letter-spacing:0.05em; margin-bottom:0.5rem;'>"
            f"Operations Navigation</div>",
            unsafe_allow_html=True,
        )

        selected_page = st.radio(
            "Select Section",
            nav_options,
            index=0,
            label_visibility="collapsed",
        )

        # Administrative / Diagnostics Section (Subtle & Separated)
        st.markdown("<hr style='border-color: #1E293B; margin: 2rem 0 1rem 0;'>", unsafe_allow_html=True)
        show_diagnostics = st.checkbox("Restricted System Diagnostics", value=False)

        # Footer branding
        st.markdown(
            f"""
            <div style="position:fixed; bottom:15px; font-size:0.72rem; color:{COLORS['text_muted']};">
                TraceX Sentinel v{APP_VERSION}<br>
                Enterprise AML Platform
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ─── Page Dispatcher ──────────────────────────────────────────────────────
    if show_diagnostics:
        render_diagnostics_page(api)
    elif selected_page == "Executive Overview":
        render_overview_page(api)
    elif selected_page == "Transaction Monitoring":
        render_monitoring_page(api)
    elif selected_page == "Alert Management":
        render_alerts_page(api)
    elif selected_page == "Network Intelligence":
        render_network_page(api)
    elif selected_page == "Investigations":
        render_investigations_page(api)


if __name__ == "__main__":
    main()

