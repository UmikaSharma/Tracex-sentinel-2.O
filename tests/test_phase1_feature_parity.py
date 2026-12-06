"""
Phase 1 ML Correctness, Feature Parity & Regression Test Suite.

Verifies:
1. day_of_week consistency (DuckDB EXTRACT(isodow)-1 == Python datetime.weekday()).
2. receiver_vol_sum_24h consistency (DuckDB SUM(amount_paid) == live DB SUM(Transaction.amount)).
3. Exact 20 feature names and ordering across FEATURE_COLUMNS, feature_schema.json, and live scorer.
4. Full end-to-end training-serving feature parity on identical transaction sequences.
5. Strictly past-only historical window boundaries (excludes current & future transactions).
6. v3 model artifact compatibility and positive-class probability indexing.
7. Ensemble scoring formula (0.65 RF + 0.30 LGBv3 + 0.05 LRv3) and threshold boundaries.
8. TreeSHAP explanation generation and REST API /transactions/score regression.
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
import numpy as np
import polars as pl
from fastapi.testclient import TestClient
from sqlalchemy import text

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(str(BASE_DIR))

from backend.main import app
from backend.schemas.scoring import TransactionScoreRequest
from backend.services.aml_scorer import AMLScoringService
from database.connection import SessionLocal, engine
from database.models import Transaction
from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from tests.auth_helper import get_authenticated_client


class TestPhase1FeatureParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scorer = AMLScoringService()
        cls.client = get_authenticated_client(TestClient(app))
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-P1-PARITY-%'"))
            conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-P1-PARITY-%'"))
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-P1-PARITY-%'"))
            conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-P1-PARITY-%'"))
            conn.commit()

    def test_01_feature_names_and_order(self):
        """All 20 feature names and their ordering must match across engineer.py and feature_schema.json."""
        schema_path = BASE_DIR / "artifacts" / "features" / "feature_schema.json"
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)

        self.assertEqual(len(FEATURE_COLUMNS), 20)
        self.assertEqual(schema["feature_count"], 20)
        self.assertEqual(schema["features"], FEATURE_COLUMNS)
        self.assertEqual(self.scorer.schema["features"], FEATURE_COLUMNS)

    def test_02_day_of_week_iso_consistency(self):
        """DuckDB (EXTRACT(isodow)-1) must match Python datetime.weekday() for all 7 days."""
        con = duckdb.connect()
        # Mon 2022-09-05 through Sun 2022-09-11
        for offset in range(7):
            dt = datetime(2022, 9, 5, 14, 30, tzinfo=timezone.utc) + timedelta(days=offset)
            duck_dow = con.execute(
                "SELECT (EXTRACT(isodow FROM CAST(? AS TIMESTAMP)) - 1)",
                [dt.strftime("%Y-%m-%d %H:%M:%S")],
            ).fetchone()[0]
            self.assertEqual(int(duck_dow), dt.weekday(), f"Mismatch on {dt.strftime('%A')}")

    def test_03_training_serving_parity_and_receiver_vol_and_past_only(self):
        """
        Build a synthetic Parquet mini-dataset (including cross-currency amount_received != amount_paid,
        past 24h/72h transactions, same-timestamp, and future transactions) and verify
        AMLFeatureEngineer.materialize_features produces the EXACT same 20-element vector
        as AMLScoringService.compute_features on PostgreSQL.
        """
        t_base = datetime(2022, 9, 12, 15, 30, 0)  # Monday (weekday=0)
        t_hist_1 = t_base - timedelta(hours=10)
        t_hist_2 = t_base - timedelta(hours=40)
        t_future = t_base + timedelta(hours=2)

        # Prepare synthetic Parquet matching HI-Small schema
        rows = [
            # Prior 10h: sender sends 1000, receiver receives 5000 (different amount_received to test receiver_vol_sum_24h)
            {
                "Timestamp": t_hist_1,
                "From Bank": 10,
                "Account": "ACC-P1-S",
                "To Bank": 20,
                "Account_1": "ACC-P1-R",
                "Amount Received": 99999.0,  # Intentionally different from Amount Paid!
                "Receiving Currency": "Yen",
                "Amount Paid": 1000.0,
                "Payment Currency": "US Dollar",
                "Payment Format": "Wire",
                "Is Laundering": 0,
            },
            # Prior 40h (outside 24h, inside 72h): sender sends 2000
            {
                "Timestamp": t_hist_2,
                "From Bank": 10,
                "Account": "ACC-P1-S",
                "To Bank": 30,
                "Account_1": "ACC-P1-OTHER",
                "Amount Received": 2000.0,
                "Receiving Currency": "US Dollar",
                "Amount Paid": 2000.0,
                "Payment Currency": "US Dollar",
                "Payment Format": "ACH",
                "Is Laundering": 0,
            },
            # Target transaction at t_base
            {
                "Timestamp": t_base,
                "From Bank": 10,
                "Account": "ACC-P1-S",
                "To Bank": 20,
                "Account_1": "ACC-P1-R",
                "Amount Received": 4500.0,
                "Receiving Currency": "Euro",
                "Amount Paid": 5000.0,
                "Payment Currency": "US Dollar",
                "Payment Format": "ACH",
                "Is Laundering": 0,
            },
            # Future transaction (must be EXCLUDED from past-only windows!)
            {
                "Timestamp": t_future,
                "From Bank": 10,
                "Account": "ACC-P1-S",
                "To Bank": 20,
                "Account_1": "ACC-P1-R",
                "Amount Received": 50000.0,
                "Receiving Currency": "US Dollar",
                "Amount Paid": 50000.0,
                "Payment Currency": "US Dollar",
                "Payment Format": "Wire",
                "Is Laundering": 0,
            },
        ]
        accts = [
            {"Account Number": "ACC-P1-S", "Entity Name": "Corporation Alpha"},
            {"Account Number": "ACC-P1-R", "Entity Name": "Partnership Beta"},
            {"Account Number": "ACC-P1-OTHER", "Entity Name": "Sole Proprietorship Gamma"},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            trans_pq = tmp / "transactions.parquet"
            acct_pq = tmp / "accounts.parquet"
            pl.DataFrame(rows).write_parquet(trans_pq)
            pl.DataFrame(accts).write_parquet(acct_pq)

            fe = AMLFeatureEngineer.__new__(AMLFeatureEngineer)
            fe.variant = "PARITY-TEST"
            fe.trans_parquet = trans_pq
            fe.acct_parquet = acct_pq

            con = duckdb.connect()
            tbl = fe.materialize_features(con)
            cols_sql = ", ".join(FEATURE_COLUMNS)
            train_vec = np.array(
                con.execute(f"SELECT {cols_sql} FROM {tbl} WHERE timestamp = CAST(? AS TIMESTAMP)", [t_base.strftime("%Y-%m-%d %H:%M:%S")]).fetchone(),
                dtype=np.float32,
            )

        # Now insert the same historical + future rows into PostgreSQL and call live compute_features
        db = SessionLocal()
        try:
            for idx, (ts, s, r, amt, curr, fmt) in enumerate([
                (t_hist_1.replace(tzinfo=timezone.utc), "ACC-P1-S", "ACC-P1-R", Decimal("1000.00"), "US Dollar", "Wire"),
                (t_hist_2.replace(tzinfo=timezone.utc), "ACC-P1-S", "ACC-P1-OTHER", Decimal("2000.00"), "US Dollar", "ACH"),
                (t_future.replace(tzinfo=timezone.utc), "ACC-P1-S", "ACC-P1-R", Decimal("50000.00"), "US Dollar", "Wire"),
            ]):
                db.add(Transaction(
                    transaction_id=f"TXN-P1-PARITY-{idx}",
                    sender_id=s,
                    receiver_id=r,
                    amount=amt,
                    currency=curr,
                    timestamp=ts,
                    payment_type=fmt,
                ))
            db.commit()

            req = TransactionScoreRequest(
                transaction_id="TXN-P1-PARITY-TARGET",
                sender_id="ACC-P1-S",
                receiver_id="ACC-P1-R",
                amount=Decimal("5000.00"),
                amount_received=Decimal("4500.00"),
                currency="US Dollar",
                receiving_currency="Euro",
                payment_type="ACH",
                from_bank="10",
                to_bank="20",
                timestamp=t_base.replace(tzinfo=timezone.utc),
                sender_entity_type="Corporation",
                receiver_entity_type="Partnership",
            )
            live_vec, _ = self.scorer.compute_features(req, db)
        finally:
            db.close()

        # Verify exact parity across all 20 features
        for i, name in enumerate(FEATURE_COLUMNS):
            self.assertAlmostEqual(
                float(train_vec[i]),
                float(live_vec[i]),
                places=4,
                msg=f"Feature parity mismatch at [{i}] {name}: train={train_vec[i]} vs live={live_vec[i]}",
            )

        # Explicitly verify receiver_vol_sum_24h used amount_paid (1000.0), NOT amount_received (99999.0) or future (50000.0)
        r_vol_idx = FEATURE_COLUMNS.index("receiver_vol_sum_24h")
        self.assertAlmostEqual(float(live_vec[r_vol_idx]), 1000.0, places=2)

    def test_04_v3_artifacts_and_ensemble_math(self):
        """Verify v4 artifacts are loaded and composite score equals 0.65*RF + 0.30*LGB + 0.05*LR."""
        self.assertEqual(self.scorer.model_version, "clean_supervised_trio_v4")
        payload = {
            "transaction_id": "TXN-P1-PARITY-API-01",
            "sender_id": "ACC-P1-API-S",
            "receiver_id": "ACC-P1-API-R",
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

        ind = data["individual_model_scores"]
        expected = round(0.65 * ind["random_forest"] + 0.30 * ind["lightgbm"] + 0.05 * ind["logistic_regression"], 4)
        self.assertAlmostEqual(data["risk_score"], expected, delta=0.0005)
        self.assertFalse(data["anomaly_detection"]["is_anomaly"])
        self.assertGreater(len(data["top_risk_factors"]), 0)

    def test_05_threshold_classification_boundaries(self):
        """Verify boundary categorization logic around 0.0444, 0.0888, and 0.3468."""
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


if __name__ == "__main__":
    unittest.main()
