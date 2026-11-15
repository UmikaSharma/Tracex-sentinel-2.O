"""
TraceX Sentinel 2.0 — Application Configuration.
Defines constants, API connectivity, color palettes, and risk thresholds.
"""

import os
from pathlib import Path

# Application Identity
APP_NAME = "TraceX Sentinel"
APP_VERSION = "2.0.0"
APP_SUBTITLE = "Enterprise AML Transaction Monitoring & Investigation Platform"

# API Connectivity
# Reads from environment variable TRACEX_API_URL or defaults to local FastAPI instance
API_BASE_URL = os.getenv("TRACEX_API_URL", "http://localhost:8000").rstrip("/")
API_TIMEOUT_SECONDS = 15.0
SCORING_TIMEOUT_SECONDS = 30.0

# Supported Currencies & Payment Types
PAYMENT_TYPES = ["ACH", "Cheque", "Credit Card", "Cash", "Reinvestment", "Wire", "Bitcoin"]
CURRENCIES = ["US Dollar", "Euro", "Bitcoin", "Yen", "Pound", "Rupee"]

# Risk Categories & Severity Ordering
RISK_CATEGORIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
ALERT_STATUSES = ["PENDING", "ESCALATED", "REVIEWED", "DISMISSED"]

# Corporate Financial Crime Design Palette
COLORS = {
    # Backgrounds
    "bg_main": "#080C14",
    "bg_surface": "#0F172A",
    "bg_card": "#161F30",
    "bg_hover": "#1E293B",
    
    # Borders
    "border_subtle": "#1E293B",
    "border_medium": "#334155",
    
    # Typography
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    
    # Brand Accents
    "accent_cyan": "#06B6D4",
    "accent_teal": "#14B8A6",
    "accent_blue": "#0284C7",
    
    # AML Risk Classification Colors
    "risk_critical": "#EF4444",   # Red
    "risk_high": "#F97316",       # Deep Amber / Orange
    "risk_medium": "#F59E0B",     # Amber / Yellow
    "risk_low": "#10B981",        # Emerald Green
    
    # Alert Status Colors
    "status_pending": "#F59E0B",    # Amber (Awaiting triage)
    "status_escalated": "#EF4444",  # Crimson (Priority investigation)
    "status_reviewed": "#06B6D4",   # Cyan (Completed analysis)
    "status_dismissed": "#64748B",  # Slate (False positive / cleared)
    
    # Detection Consensus Colors
    "consensus_strong": "#10B981",
    "consensus_moderate": "#06B6D4",
    "consensus_divergent": "#F59E0B",
}

# Operating Alert Threshold (Tuned on HI-Small Validation Data)
DEFAULT_ALERT_THRESHOLD = 0.1259

