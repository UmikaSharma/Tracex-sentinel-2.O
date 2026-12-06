"""
TraceX Sentinel 2.0 — Frontend React Migration Verification Test Suite.

Verifies:
1. React application structure and all required components/pages.
2. Vite production build artifacts exist and are populated.
3. Strict Model Name Obfuscation across analyst-facing React views.
4. Timestamp regression verification (ISO 8601 with timezone offsets, UTC normalization).
5. Database alert-transaction linkage verification (no orphaned alerts).
"""

import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

# Workspace root
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
os.chdir(str(ROOT_DIR))

from backend.schemas.transaction import TransactionCreate
from backend.schemas.scoring import TransactionScoreRequest
from database.connection import get_db
from database.models import Alert, Transaction


class TestFrontendMigration(unittest.TestCase):
    """Test suite verifying the React frontend migration and data integrity fixes."""

    def setUp(self):
        self.frontend_dir = ROOT_DIR / "frontend"
        self.src_dir = self.frontend_dir / "src"

    # ─── 1. Frontend File Architecture ───────────────────────────────────────
    def test_frontend_project_scaffold_exists(self):
        """Verifies all essential configuration files exist in frontend/."""
        expected_configs = [
            "package.json",
            "vite.config.ts",
            "tsconfig.json",
            "tsconfig.node.json",
            "tailwind.config.js",
            "postcss.config.js",
            "index.html",
        ]
        for config_file in expected_configs:
            file_path = self.frontend_dir / config_file
            self.assertTrue(file_path.exists(), f"Missing config file: {config_file}")

    def test_all_six_pages_exist(self):
        """Verifies all 5 analyst pages plus restricted diagnostics exist in React."""
        expected_pages = [
            "OverviewPage.tsx",
            "MonitoringPage.tsx",
            "AlertsPage.tsx",
            "NetworkPage.tsx",
            "InvestigationsPage.tsx",
            "DiagnosticsPage.tsx",
        ]
        pages_dir = self.src_dir / "pages"
        for page in expected_pages:
            file_path = pages_dir / page
            self.assertTrue(file_path.exists(), f"Missing React page: {page}")

    def test_core_ui_and_chart_components_exist(self):
        """Verifies all required reusable UI components and Recharts charts exist."""
        ui_components = ["Badge.tsx", "Button.tsx", "Card.tsx", "Drawer.tsx", "Input.tsx", "Modal.tsx", "Skeleton.tsx"]
        charts = ["RiskDonutChart.tsx", "WorkflowBarChart.tsx", "ActivityTimelineChart.tsx", "ShapAttributionChart.tsx", "NetworkGraph.tsx"]
        
        for c in ui_components:
            self.assertTrue((self.src_dir / "components" / "ui" / c).exists(), f"Missing UI component: {c}")
        for c in charts:
            self.assertTrue((self.src_dir / "components" / "charts" / c).exists(), f"Missing chart component: {c}")

    # ─── 2. Production Build Verification ────────────────────────────────────
    def test_production_build_artifacts_present(self):
        """Verifies Vite production build generated valid dist/index.html and asset bundles."""
        dist_dir = self.frontend_dir / "dist"
        self.assertTrue(dist_dir.exists(), "frontend/dist directory missing")
        index_html = dist_dir / "index.html"
        self.assertTrue(index_html.exists(), "dist/index.html missing")
        self.assertGreater(index_html.stat().st_size, 200, "dist/index.html is empty")

        assets_dir = dist_dir / "assets"
        self.assertTrue(assets_dir.exists(), "dist/assets missing")
        js_files = list(assets_dir.glob("*.js"))
        css_files = list(assets_dir.glob("*.css"))
        self.assertGreaterEqual(len(js_files), 1, "Compiled JS bundle missing")
        self.assertGreaterEqual(len(css_files), 1, "Compiled CSS bundle missing")

    # ─── 3. Strict Obfuscation of Internal Algorithm Names ───────────────────
    def test_analyst_facing_react_pages_obfuscate_internal_models(self):
        """
        STRICT REQUIREMENT: Never display internal algorithm names in analyst-facing screens.
        Forbidden names: Random Forest, XGBoost, LightGBM, CatBoost, Logistic Regression,
        Stacking, Soft Voting, Platt Calibration, Isolation Forest.
        Must NOT appear in analyst pages: OverviewPage, MonitoringPage, AlertsPage, NetworkPage, InvestigationsPage.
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

        analyst_pages = [
            "OverviewPage.tsx",
            "MonitoringPage.tsx",
            "AlertsPage.tsx",
            "NetworkPage.tsx",
            "InvestigationsPage.tsx",
        ]

        pages_dir = self.src_dir / "pages"
        for page_name in analyst_pages:
            page_path = pages_dir / page_name
            with open(page_path, "r", encoding="utf-8") as f:
                content = f.read()

            for term in forbidden_terms:
                self.assertNotIn(
                    term,
                    content,
                    f"Forbidden algorithm name '{term}' found in analyst screen {page_name}",
                )

    # ─── 4. Timestamp Normalization Regression Tests ─────────────────────────
    def test_timestamp_with_positive_offset_normalizes_to_utc(self):
        """
        Verifies bug fix for:
        ValueError: time data '2022-09-01T05:59:00+05:30' doesn't match the expected format.
        """
        ts_offset = "2022-09-01T05:59:00+05:30"
        tx_req = TransactionCreate(
            transaction_id="TXN-TS-TEST-001",
            sender_id="ACC-001",
            receiver_id="ACC-002",
            amount=1500.00,
            currency="USD",
            timestamp=ts_offset,
            payment_type="ACH",
        )
        # Should be converted to UTC
        self.assertEqual(tx_req.timestamp.tzinfo, timezone.utc)
        # 05:59:00 +05:30 is 00:29:00 UTC
        self.assertEqual(tx_req.timestamp.hour, 0)
        self.assertEqual(tx_req.timestamp.minute, 29)

    def test_scoring_request_timestamp_normalizes_to_utc(self):
        """Verifies TransactionScoreRequest normalizes mixed timezone strings to UTC."""
        ts_offset = "2024-09-15T14:30:00+05:30"
        score_req = TransactionScoreRequest(
            transaction_id="TXN-SCORE-TS-001",
            sender_id="8000EBD30",
            receiver_id="8000F5340",
            amount=50000.00,
            currency="US Dollar",
            timestamp=ts_offset,
            payment_type="Wire",
        )
        self.assertEqual(score_req.timestamp.tzinfo, timezone.utc)
        # 14:30 +05:30 is 09:00 UTC
        self.assertEqual(score_req.timestamp.hour, 9)
        self.assertEqual(score_req.timestamp.minute, 0)

    # ─── 5. Alert-Transaction Linkage Integrity ──────────────────────────────
    def test_all_database_alerts_have_linked_transactions(self):
        """Verifies that no orphaned alerts exist in the PostgreSQL database."""
        db = next(get_db())
        alerts = db.query(Alert).all()
        self.assertGreater(len(alerts), 0, "No alerts found in database to verify")

        orphaned = []
        for a in alerts:
            t = db.query(Transaction).filter(Transaction.transaction_id == a.transaction_id).first()
            if not t:
                orphaned.append((a.alert_id, a.transaction_id))

        self.assertEqual(len(orphaned), 0, f"Found orphaned alerts with missing transactions: {orphaned}")


if __name__ == "__main__":
    unittest.main()

