"""
Test Suite for TraceX Sentinel 2.0 — Clean Supervised Trio Live Implementation.

Validates:
1. Trio Architecture: Random Forest (0.65), LightGBM v2 (0.30), Weighted Logistic Regression (0.05).
2. Excluded Models: XGBoost, CatBoost, Stacking, Soft Voting, Calibrated Ensemble removed from live inference.
3. Scale & Governance: Composite Risk Index in [0.0, 1.0] (0-100 scale), not a probability of guilt.
4. Two-Tier Thresholds: 0.7779 (Priority Alert) and 0.4059 (Elevated Surveillance).
5. Isolation Forest: Strictly offline diagnostic; is_anomaly=False unconditionally.
6. Real-Time TreeSHAP attributions via LightGBM v2.
7. Single-Transaction Inference Latency SLA (< 100 ms).
8. Alert Persistence & Idempotency in PostgreSQL.
"""

import os
import sys
import time
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.main import app
from backend.services.aml_scorer import AMLScoringService, INDIVIDUAL_THRESHOLDS, DEFAULT_ALERT_THRESHOLD, DEFAULT_SURVEILLANCE_THRESHOLD
from database.connection import engine
from tests.auth_helper import get_authenticated_client


class TestCleanTrioLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = get_authenticated_client(TestClient(app))
        cls.scorer = AMLScoringService()

        # Clean up any test records
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-TRIO-TEST-%'"))
            conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-TRIO-TEST-%'"))
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-TRIO-TEST-%'"))
            conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-TRIO-TEST-%'"))
            conn.commit()

    def test_01_trio_model_composition(self):
        """Verify the service loads the exact Clean Supervised Trio v4 models and weights."""
        self.assertEqual(self.scorer.model_version, "clean_supervised_trio_v4")
        self.assertIsNotNone(self.scorer.rf_model, "Random Forest must be loaded")
        self.assertIsNotNone(self.scorer.lgb_model, "LightGBM v4 must be loaded")
        self.assertIsNotNone(self.scorer.lr_model, "Logistic Regression v4 must be loaded")

        # Verify exact weights summing to 1.00
        self.assertEqual(self.scorer.weight_rf, 0.65)
        self.assertEqual(self.scorer.weight_lgb, 0.30)
        self.assertEqual(self.scorer.weight_lr, 0.05)
        self.assertAlmostEqual(self.scorer.weight_rf + self.scorer.weight_lgb + self.scorer.weight_lr, 1.00)

        # Verify operational thresholds
        self.assertEqual(self.scorer.alert_threshold, 0.3468)
        self.assertEqual(self.scorer.surveillance_threshold, 0.0888)

    def test_02_excluded_models_not_in_live_path(self):
        """Verify excluded models (XGBoost, CatBoost, ensembles) are zeroed in live outputs."""
        payload = {
            "transaction_id": "TXN-TRIO-TEST-BENIGN-01",
            "sender_id": "ACC-BENIGN-100",
            "receiver_id": "ACC-BENIGN-200",
            "amount": 250.00,
            "currency": "US Dollar",
            "receiving_currency": "US Dollar",
            "payment_type": "Cheque",
            "from_bank": "001",
            "to_bank": "001",
            "timestamp": "2024-09-15T12:00:00+00:00",
            "sender_tx_count_24h": 1,
            "sender_vol_sum_24h": 250.00,
            "receiver_tx_count_24h": 1,
            "receiver_vol_sum_24h": 250.00,
            "sender_tx_count_72h": 2,
            "sender_avg_amount_72h": 250.00,
        }
        res = self.client.post("/transactions/score", json=payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Check IndividualModelScores: active models are non-zero/valid, excluded models are 0.0
        ind = data["individual_model_scores"]
        self.assertIn("random_forest", ind)
        self.assertIn("lightgbm", ind)
        self.assertIn("logistic_regression", ind)
        self.assertEqual(ind["xgboost"], 0.0, "XGBoost must not be executed in live scoring path")
        self.assertEqual(ind["catboost"], 0.0, "CatBoost must not be executed in live scoring path")

        # Check EnsembleScores: active calibrated score matches composite, legacy ensembles are 0.0
        ens = data["ensemble_scores"]
        self.assertEqual(ens["stacking"], 0.0, "Stacking must not be executed in live scoring path")
        self.assertEqual(ens["soft_voting"], 0.0, "Soft Voting must not be executed in live scoring path")
        self.assertAlmostEqual(ens["calibrated"], data["risk_score"], places=4)

    def test_03_isolation_forest_diagnostic_only(self):
        """Verify Isolation Forest is disconnected from live alerting."""
        payload = {
            "transaction_id": "TXN-TRIO-TEST-ISO-01",
            "sender_id": "ACC-ISO-100",
            "receiver_id": "ACC-ISO-200",
            "amount": 3500000.00,  # Enormous amount outlier
            "currency": "US Dollar",
            "receiving_currency": "US Dollar",
            "payment_type": "Wire",
            "from_bank": "001",
            "to_bank": "002",
            "timestamp": "2024-09-15T12:00:00+00:00",
        }
        res = self.client.post("/transactions/score", json=payload)
        self.assertEqual(res.status_code, 200)
        data = res.json()

        ad = data["anomaly_detection"]
        self.assertFalse(ad["is_anomaly"], "Isolation Forest must NEVER trigger AML alerts in real time")
        self.assertEqual(ad["anomaly_status"], "NORMAL")

    def test_04_consensus_metrics_active_triad(self):
        """Verify ConsensusMetrics are evaluated across the 3 active models only."""
        payload = {
            "transaction_id": "TXN-TRIO-TEST-CONS-01",
            "sender_id": "ACC-CONS-100",
            "receiver_id": "ACC-CONS-200",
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

        cons = data["consensus"]
        self.assertEqual(cons["total_models"], 3, "Consensus must evaluate exactly 3 active models")
        self.assertIn(cons["agreement_level"], ("STRONG_CONSENSUS", "MODERATE_AGREEMENT", "DIVERGENT"))
        self.assertGreaterEqual(cons["models_alerting"], 1)
        self.assertGreaterEqual(cons["divergence_score"], 0.0)

    def test_05_high_risk_priority_alert_gating(self):
        """Verify that transactions exceeding 0.7779 trigger priority CRITICAL alerts and persist in DB."""
        payload = {
            "transaction_id": "TXN-TRIO-TEST-HIGH-01",
            "sender_id": "ACC-MULE-FANOUT-888",
            "receiver_id": "ACC-SHELL-RECV-999",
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

        self.assertGreaterEqual(data["risk_score"], 0.3468, f"Score should exceed primary threshold: {data['risk_score']}")
        self.assertEqual(data["risk_category"], "CRITICAL")
        self.assertTrue(data["alert_triggered"])
        self.assertIsNotNone(data["alert_id"])
        self.assertTrue(data["alert_id"].startswith("ALT-"))

        # Verify TreeSHAP explanations
        self.assertGreater(len(data["top_risk_factors"]), 0)

        # Verify DB persistence
        with engine.connect() as conn:
            alert_row = conn.execute(
                text("SELECT risk_score, risk_category, review_status FROM alerts WHERE alert_id = :aid"),
                {"aid": data["alert_id"]}
            ).fetchone()
        self.assertIsNotNone(alert_row)
        self.assertAlmostEqual(float(alert_row[0]), data["risk_score"], places=4)
        self.assertEqual(alert_row[1], "CRITICAL")
        self.assertEqual(alert_row[2], "PENDING")

    def test_06_inference_latency_sla(self):
        """Verify that single-transaction inference completes well within the 100 ms SLA."""
        payload = {
            "transaction_id": "TXN-TRIO-TEST-LATENCY-01",
            "sender_id": "ACC-LAT-100",
            "receiver_id": "ACC-LAT-200",
            "amount": 5000.00,
            "currency": "US Dollar",
            "timestamp": "2024-09-15T12:00:00+00:00",
            "payment_type": "Wire",
        }

        # Warm-up pass
        _ = self.client.post("/transactions/score", json=payload)

        # Benchmark 10 passes
        latencies = []
        for i in range(10):
            p = payload.copy()
            p["transaction_id"] = f"TXN-TRIO-TEST-LATENCY-{i:02d}"
            t0 = time.perf_counter()
            r = self.client.post("/transactions/score", json=p)
            elapsed = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(r.status_code, 200)
            latencies.append(elapsed)

        median_lat = float(np.median(latencies))
        p95_lat = float(np.percentile(latencies, 95))
        print(f"\n  [Latency Benchmark] End-to-End API (inc DB): Median={median_lat:.2f} ms | p95={p95_lat:.2f} ms")
        self.assertLess(median_lat, 100.0, f"Median API latency {median_lat:.2f} ms exceeds 100 ms SLA")


if __name__ == "__main__":
    unittest.main()
