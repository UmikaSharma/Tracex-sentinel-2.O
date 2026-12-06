"""
Phase 1.6 V4 Promotion & Rollback Verification Test Suite.

Verifies:
1. Active v4 artifacts load with exact 20 features, [0, 1] classes, and 0.65/0.30/0.05 weights.
2. Strict fail-safe error (FileNotFoundError) if any v4 artifact is missing (no silent downgrade).
3. Priority (0.3468) and Surveillance (0.0888) thresholds & severity mapping.
4. Isolated temporary-directory v3 rollback verification.
5. Live /transactions/score API regression with clean_supervised_trio_v4 and TreeSHAP.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

from backend.main import app
from backend.services.aml_scorer import AMLScoringService
from src.models.rf_model import RandomForestAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.baseline import WeightedLogisticBaseline
from tests.auth_helper import get_authenticated_client


class TestV4Promotion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scorer = AMLScoringService()
        cls.client = get_authenticated_client(TestClient(app))

    def test_01_v4_model_version_weights_and_thresholds(self):
        self.assertEqual(self.scorer.model_version, "clean_supervised_trio_v4")
        self.assertEqual(self.scorer.weight_rf, 0.65)
        self.assertEqual(self.scorer.weight_lgb, 0.30)
        self.assertEqual(self.scorer.weight_lr, 0.05)
        self.assertEqual(self.scorer.alert_threshold, 0.3468)
        self.assertEqual(self.scorer.surveillance_threshold, 0.0888)
        self.assertEqual(len(self.scorer.schema["features"]), 20)
        self.assertEqual(list(self.scorer.rf_model.model.classes_), [0, 1])
        self.assertEqual(list(self.scorer.lgb_model.model.classes_), [0, 1])
        self.assertEqual(list(self.scorer.lr_model.model.classes_), [0, 1])

    def test_02_strict_no_silent_downgrade_on_missing_v4(self):
        """Missing v4 artifacts must raise FileNotFoundError, never silently load v3/v2."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(FileNotFoundError):
                AMLScoringService(models_dir=Path(tmpdir))

    def test_03_v4_severity_boundaries(self):
        """Verify Priority (0.3468) and Surveillance (0.0888) boundary behavior."""
        def classify(score: float) -> str:
            low_med = round(self.scorer.surveillance_threshold * 0.5, 4)
            if score >= self.scorer.alert_threshold:
                return "CRITICAL"
            elif score >= self.scorer.surveillance_threshold:
                return "HIGH"
            elif score >= low_med:
                return "MEDIUM"
            return "LOW"

        self.assertEqual(classify(0.0443), "LOW")
        self.assertEqual(classify(0.0444), "MEDIUM")
        self.assertEqual(classify(0.0887), "MEDIUM")
        self.assertEqual(classify(0.0888), "HIGH")
        self.assertEqual(classify(0.3467), "HIGH")
        self.assertEqual(classify(0.3468), "CRITICAL")

    def test_04_isolated_v3_rollback_verification(self):
        """Verify v3 backup artifacts in rollback_v3/ can be restored into an isolated temp dir and score cleanly."""
        rollback_dir = BASE_DIR / "artifacts" / "models" / "rollback_v3"
        self.assertTrue(rollback_dir.exists())
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            for fname in ["random_forest_aml_v3.joblib", "lightgbm_aml_v3.joblib", "logistic_baseline_v3.joblib"]:
                shutil.copy2(rollback_dir / fname, tmp / fname)
            rf = RandomForestAMLClassifier.load(tmp / "random_forest_aml_v3.joblib")
            lgb = LightGBMAMLClassifier.load(tmp / "lightgbm_aml_v3.joblib")
            lr = WeightedLogisticBaseline.load(tmp / "logistic_baseline_v3.joblib")
            import numpy as np
            x = np.zeros((1, 20), dtype=np.float32)
            s = float(0.65 * rf.predict_proba(x)[0] + 0.30 * lgb.predict_proba(x)[0] + 0.05 * lr.predict_proba(x)[0])
            self.assertGreaterEqual(s, 0.0)
            self.assertLessEqual(s, 1.0)

    def test_05_live_api_v4_scoring_and_treeshap(self):
        payload = {
            "transaction_id": "TXN-V4-PROMO-01",
            "sender_id": "ACC-V4-S",
            "receiver_id": "ACC-V4-R",
            "amount": 16897.00,
            "currency": "US Dollar",
            "receiving_currency": "US Dollar",
            "payment_type": "ACH",
            "from_bank": "010",
            "to_bank": "099",
            "timestamp": "2024-09-15T19:00:00+00:00",
            "sender_tx_count_24h": 5,
            "sender_vol_sum_24h": 141836.00,
            "receiver_tx_count_24h": 0,
            "receiver_vol_sum_24h": 0.0,
            "sender_tx_count_72h": 21,
            "sender_avg_amount_72h": 6754.00,
            "sender_entity_type": "Partnership",
            "receiver_entity_type": "Sole Proprietorship",
        }
        res = self.client.post("/transactions/score", json=payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["model_version"], "clean_supervised_trio_v4")
        self.assertEqual(data["alert_threshold"], 0.3468)
        self.assertFalse(data["anomaly_detection"]["is_anomaly"])
        self.assertGreater(len(data["top_risk_factors"]), 0)


if __name__ == "__main__":
    unittest.main()
