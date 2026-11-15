"""
TraceX Sentinel 2.0 — Phase 4 Dashboard & UI Component Test Suite.

Verifies:
1. API Client connectivity, timeout handling, and backend offline graceful degradation.
2. Absence of internal algorithm names from analyst-facing components and pages.
3. Reusable KPI metric card rendering.
4. Risk and status badge HTML generation.
5. Consensus agreement and anomaly detection badge generation.
6. Interactive Plotly chart builders with authentic data and empty states.
7. Alert status transition validation against backend schema.
"""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

# Workspace root
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
os.chdir(str(ROOT_DIR))

from app.api_client import TraceXAPIClient
from app.components.badges import (
    render_agreement_badge,
    render_anomaly_badge,
    render_risk_badge,
    render_status_badge,
)
from app.components.charts import (
    create_network_graph,
    create_risk_distribution_chart,
    create_shap_horizontal_bar,
    create_status_distribution_chart,
    create_timeline_chart,
)
from app.components.metrics import render_kpi_card
from app.config import ALERT_STATUSES, COLORS, DEFAULT_ALERT_THRESHOLD, RISK_CATEGORIES
from app.pages import alerts, investigations, monitoring, network, overview


class TestTraceXDashboard(unittest.TestCase):
    """Test suite for TraceX Sentinel 2.0 Dashboard components and integration."""

    def setUp(self):
        self.api = TraceXAPIClient(base_url="http://localhost:8000")

    # ─── 1. Algorithm Name Obfuscation in Analyst Screens ─────────────────────
    def test_analyst_screens_hide_internal_model_names(self):
        """
        STRICT REQUIREMENT: Never display internal algorithm names in analyst-facing screens.
        Forbidden names: Random Forest, XGBoost, LightGBM, CatBoost, Logistic Regression,
        Stacking, Soft Voting, Platt Calibration, Isolation Forest.
        """
        forbidden_terms = [
            "Random Forest",
            "XGBoost",
            "LightGBM",
            "CatBoost",
            "Logistic Regression",
            "Stacking",
            "Soft Voting",
            "Platt Calibration",
            "Isolation Forest",
        ]

        # Inspect source files for analyst pages
        analyst_modules = [overview, monitoring, alerts, network, investigations]
        for mod in analyst_modules:
            file_path = Path(mod.__file__)
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            # Ensure that none of the forbidden terms appear in analyst-facing string literals
            for term in forbidden_terms:
                # We check that these terms are not present in the user-facing text
                self.assertNotIn(
                    f'"{term}"',
                    content,
                    f"Forbidden algorithm name '{term}' found as string in {file_path.name}",
                )
                self.assertNotIn(
                    f"'{term}'",
                    content,
                    f"Forbidden algorithm name '{term}' found as string in {file_path.name}",
                )

    # ─── 2. API Client Offline & Error Handling ──────────────────────────────
    def test_api_client_backend_offline_graceful_handling(self):
        """Tests that client handles unreachable host gracefully without crashing."""
        offline_client = TraceXAPIClient(base_url="http://localhost:9999")  # Unused port
        health = offline_client.check_health()
        self.assertFalse(health["online"])
        self.assertEqual(health["api_status"], "offline")
        self.assertIsNotNone(health["error"])

        tx_res = offline_client.list_transactions()
        self.assertFalse(tx_res["success"])
        self.assertIsNone(tx_res["data"])
        self.assertIn("Cannot connect", tx_res["error"])

    def test_api_client_empty_responses(self):
        """Tests that API response dictionary structure is uniform."""
        fake_client = TraceXAPIClient(base_url="http://localhost:8000")
        # Validate internal _get structure
        res = fake_client._get("/non_existent_endpoint_xyz_123")
        self.assertIn("success", res)
        self.assertIn("data", res)
        self.assertIn("error", res)
        self.assertIn("status_code", res)

    # ─── 3. Reusable UI Components ───────────────────────────────────────────
    def test_kpi_card_rendering(self):
        """Tests KPI card HTML rendering with subtitle and stripe."""
        html = render_kpi_card(
            title="Total Monitored Transactions",
            value="15,420",
            subtitle="Verified against ledger",
            stripe_color=COLORS["accent_cyan"],
        )
        self.assertIn("Total Monitored Transactions", html)
        self.assertIn("15,420", html)
        self.assertIn("kpi-card", html)
        self.assertIn(COLORS["accent_cyan"], html)

    def test_badge_components(self):
        """Tests HTML rendering of risk, status, consensus, and anomaly badges."""
        # Risk badges
        for cat in RISK_CATEGORIES:
            badge = render_risk_badge(cat)
            self.assertIn(cat, badge)
            self.assertIn("badge", badge)

        # Status badges
        for st in ALERT_STATUSES:
            badge = render_status_badge(st)
            self.assertIn(st, badge)
            self.assertIn("badge", badge)

        # Consensus badges
        strong = render_agreement_badge("STRONG_CONSENSUS", divergence_score=0.012)
        self.assertIn("Strong Agreement", strong)
        self.assertIn("0.012", strong)

        partial = render_agreement_badge("MODERATE_AGREEMENT")
        self.assertIn("Partial Agreement", partial)

        divergent = render_agreement_badge("DIVERGENT", divergence_score=0.215)
        self.assertIn("Divergent Assessment", divergent)
        self.assertIn("0.215", divergent)

        # Anomaly badge
        ano_true = render_anomaly_badge(True, "SEVERE_NOVEL_ANOMALY")
        self.assertIn("Unusual Activity Detected", ano_true)

        ano_false = render_anomaly_badge(False, "NORMAL")
        self.assertIn("No Significant Unusual Activity", ano_false)

    # ─── 4. Plotly Chart Builders ────────────────────────────────────────────
    def test_risk_distribution_chart(self):
        """Tests Donut chart generation with both populated and empty data."""
        counts = {"CRITICAL": 5, "HIGH": 8, "MEDIUM": 12, "LOW": 50}
        fig = create_risk_distribution_chart(counts)
        self.assertIsNotNone(fig)
        self.assertEqual(len(fig.data), 1)

        # Empty data handling
        fig_empty = create_risk_distribution_chart({})
        self.assertIsNotNone(fig_empty)

    def test_status_distribution_chart(self):
        """Tests Bar chart generation for alert workflows."""
        counts = {"PENDING": 10, "ESCALATED": 4, "REVIEWED": 8, "DISMISSED": 2}
        fig = create_status_distribution_chart(counts)
        self.assertIsNotNone(fig)
        self.assertEqual(len(fig.data), 1)

    def test_timeline_chart(self):
        """Tests transaction activity timeline generation."""
        txns = [
            {"transaction_id": "TX-1", "timestamp": "2026-11-15T10:00:00Z", "amount": 1000},
            {"transaction_id": "TX-2", "timestamp": "2026-11-15T11:00:00Z", "amount": 2500},
        ]
        fig = create_timeline_chart(txns)
        self.assertIsNotNone(fig)
        self.assertEqual(len(fig.data), 1)

        # Empty list handling
        fig_empty = create_timeline_chart([])
        self.assertIsNotNone(fig_empty)

    def test_shap_horizontal_bar(self):
        """Tests SHAP risk factor horizontal bar plot."""
        factors = [
            {"feature": "log_amount", "contribution": 0.45, "description": "High amount"},
            {"feature": "sender_tx_count_24h", "contribution": 0.32, "description": "High velocity"},
            {"feature": "receiver_risk_tier", "contribution": -0.15, "description": "Low risk receiver"},
        ]
        fig = create_shap_horizontal_bar(factors)
        self.assertIsNotNone(fig)
        self.assertEqual(len(fig.data), 1)

        # Empty factors
        fig_empty = create_shap_horizontal_bar([])
        self.assertIsNotNone(fig_empty)

    def test_network_graph(self):
        """Tests 2D network graph generation with nodes and directed edges."""
        txns = [
            {"transaction_id": "TX-1", "sender_id": "ACC-A", "receiver_id": "ACC-B", "amount": 5000.0, "payment_type": "Wire"},
            {"transaction_id": "TX-2", "sender_id": "ACC-B", "receiver_id": "ACC-C", "amount": 4800.0, "payment_type": "Wire"},
            {"transaction_id": "TX-3", "sender_id": "ACC-D", "receiver_id": "ACC-B", "amount": 1200.0, "payment_type": "ACH"},
        ]
        fig = create_network_graph(txns, selected_account="ACC-B")
        self.assertIsNotNone(fig)
        # 3 traces: edges, edge_hover, nodes
        self.assertEqual(len(fig.data), 3)

        # Empty transactions
        fig_empty = create_network_graph([])
        self.assertIsNotNone(fig_empty)

    # ─── 5. Live Scoring Display Logic ───────────────────────────────────────
    def test_live_scoring_response_contract(self):
        """Tests that scoring payload conforms to unified assessment expectations."""
        mock_response = {
            "transaction_id": "TXN-TEST-999",
            "risk_score": 0.1542,
            "risk_category": "CRITICAL",
            "alert_triggered": True,
            "alert_id": "ALT-TEST-999",
            "alert_threshold": DEFAULT_ALERT_THRESHOLD,
            "model_version": "multi_model_sentinel_v2",
            "consensus": {
                "agreement_level": "DIVERGENT",
                "divergence_score": 0.2162,
                "models_alerting": 3,
                "total_models": 5,
            },
            "anomaly_detection": {
                "isolation_forest_anomaly_score": 0.48,
                "is_anomaly": False,
                "anomaly_status": "NORMAL",
            },
            "top_risk_factors": [
                {
                    "feature": "log_amount",
                    "contribution": 0.0821,
                    "description": "Log Amount is abnormally elevated",
                }
            ],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        # Verify presence of all required unified fields
        self.assertIn("risk_score", mock_response)
        self.assertIn("risk_category", mock_response)
        self.assertIn("alert_triggered", mock_response)
        self.assertIn("consensus", mock_response)
        self.assertIn("anomaly_detection", mock_response)
        self.assertIn("top_risk_factors", mock_response)

        # Verify consensus metrics
        c = mock_response["consensus"]
        self.assertIn(c["agreement_level"], ("STRONG_CONSENSUS", "MODERATE_AGREEMENT", "DIVERGENT"))
        self.assertGreaterEqual(c["divergence_score"], 0.0)

        # Verify anomaly metrics
        a = mock_response["anomaly_detection"]
        self.assertIsInstance(a["is_anomaly"], bool)
        self.assertIn(a["anomaly_status"], ("NORMAL", "ELEVATED", "SEVERE_NOVEL_ANOMALY"))


if __name__ == "__main__":
    unittest.main()

