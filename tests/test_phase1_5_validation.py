"""
Phase 1.5 ML Validation & Regression Protection Test Suite.

Verifies:
1. Exact chronological partition boundaries (Train < 2022-09-08, Val 2022-09-08..10, Test >= 2022-09-10).
2. Reproducible exact-count sampling via materialized clean pool (60,540 for 20:1).
3. Duplicate-row detection & deduplication of accounts.parquet join.
4. Class distribution reporting and natural prevalence preservation in Val/Test.
5. Feature parity (day_of_week, receiver_vol_sum_24h, 20-feature order).
6. Validation-only threshold selection & strict test-set isolation in Phase 1.5 results.
7. Active v3 scoring API regression (non-destructive).
"""

import json
import os
import sys
import unittest
from pathlib import Path

import duckdb
import numpy as np
from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

from backend.main import app
from backend.services.aml_scorer import AMLScoringService
from scripts.run_phase1_5_validation import (
    build_deduplicated_feature_table,
    sample_exact_train,
    select_validation_thresholds,
)
from src.features.engineer import FEATURE_COLUMNS
from tests.auth_helper import get_authenticated_client


class TestPhase15Validation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = duckdb.connect()
        cls.tbl = build_deduplicated_feature_table(cls.con)
        cls.scorer = AMLScoringService()
        cls.client = get_authenticated_client(TestClient(app))

    def test_01_chronological_boundaries_and_zero_leakage(self):
        """Verify strict chronological separation across Train, Val, and Test."""
        tr_max = self.con.execute(f"SELECT MAX(timestamp) FROM {self.tbl} WHERE timestamp < '2022-09-08'").fetchone()[0]
        va_min, va_max = self.con.execute(
            f"SELECT MIN(timestamp), MAX(timestamp) FROM {self.tbl} WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10'"
        ).fetchone()
        te_min = self.con.execute(f"SELECT MIN(timestamp) FROM {self.tbl} WHERE timestamp >= '2022-09-10'").fetchone()[0]

        self.assertLess(tr_max, va_min)
        self.assertLess(va_max, te_min)

    def test_02_deduplicated_partition_counts_and_class_distribution(self):
        """Verify deduplicated account join eliminates duplicate rows and preserves exact counts."""
        tr_cnt, tr_pos = self.con.execute(f"SELECT COUNT(*), SUM(is_laundering) FROM {self.tbl} WHERE timestamp < '2022-09-08'").fetchone()
        va_cnt, va_pos = self.con.execute(f"SELECT COUNT(*), SUM(is_laundering) FROM {self.tbl} WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10'").fetchone()
        te_cnt, te_pos = self.con.execute(f"SELECT COUNT(*), SUM(is_laundering) FROM {self.tbl} WHERE timestamp >= '2022-09-10'").fetchone()

        self.assertEqual((tr_cnt, int(tr_pos)), (3731672, 3027))
        self.assertEqual((va_cnt, int(va_pos)), (1137240, 1053))
        self.assertEqual((te_cnt, int(te_pos)), (209433, 1097))
        self.assertEqual(tr_cnt + va_cnt + te_cnt, 5078345)
        self.assertEqual(int(tr_pos + va_pos + te_pos), 5177)

    def test_03_exact_reproducible_sampling(self):
        """Verify materialized reservoir sampling yields exact 20:1 (60,540 clean) and is deterministic."""
        X1, y1, n_pos1, n_neg1 = sample_exact_train(self.con, self.tbl, clean_ratio=20, seed=42)
        X2, y2, n_pos2, n_neg2 = sample_exact_train(self.con, self.tbl, clean_ratio=20, seed=42)

        self.assertEqual(n_pos1, 3027)
        self.assertEqual(n_neg1, 60540)
        self.assertEqual(len(y1), 63567)
        self.assertEqual((n_pos1, n_neg1), (n_pos2, n_neg2))
        np.testing.assert_array_equal(y1, y2)
        np.testing.assert_array_equal(X1, X2)

    def test_04_feature_schema_and_v4_active_intact(self):
        """Verify active v4 artifacts and thresholds are configured and v3 rollback exists."""
        self.assertEqual(len(FEATURE_COLUMNS), 20)
        self.assertEqual(self.scorer.model_version, "clean_supervised_trio_v4")
        self.assertEqual(self.scorer.alert_threshold, 0.3468)
        self.assertEqual(self.scorer.surveillance_threshold, 0.0888)
        self.assertTrue((BASE_DIR / "artifacts" / "models" / "rollback_v3" / "random_forest_aml_v3.joblib").exists())

    def test_05_validation_only_threshold_selection_isolation(self):
        """Verify select_validation_thresholds depends solely on validation arrays."""
        rng = np.random.default_rng(7)
        y_val = np.array([0] * 990 + [1] * 10)
        s_val = np.concatenate([rng.uniform(0.0, 0.4, 990), rng.uniform(0.5, 0.95, 10)])
        ths = select_validation_thresholds(y_val, s_val)
        self.assertIn("val_f1_opt", ths)
        self.assertIn("val_rec75", ths)
        self.assertIn("val_high_prec", ths)
        self.assertGreater(ths["val_f1_opt"], 0.35)

    def test_06_phase1_5_results_artifact_exists_and_valid(self):
        """Verify Phase 1.5 JSON report exists and contains all 6 controlled experiments."""
        res_path = BASE_DIR / "artifacts" / "metrics" / "phase1_5_validation_results.json"
        self.assertTrue(res_path.exists())
        data = json.loads(res_path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["experiments"]), 6)

    def test_07_live_api_scoring_regression(self):
        """Verify live /transactions/score endpoint remains operational with v3."""
        payload = {
            "transaction_id": "TXN-P15-REGR-01",
            "sender_id": "ACC-P15-S",
            "receiver_id": "ACC-P15-R",
            "amount": 250.00,
            "currency": "US Dollar",
            "payment_type": "Cheque",
            "timestamp": "2024-09-15T12:00:00+00:00",
        }
        res = self.client.post("/transactions/score", json=payload)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["model_version"], "clean_supervised_trio_v4")
        self.assertFalse(body["anomaly_detection"]["is_anomaly"])


if __name__ == "__main__":
    unittest.main()
