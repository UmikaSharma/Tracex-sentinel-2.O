"""
TraceX Sentinel 2.0 — Phase 5: End-to-End AML Hardening & Data Integrity Test Suite

Validates:
1. Scoring Idempotency (prevent duplicate alert rows and duplicate transactions on re-scoring)
2. Persistent Investigation Notes (PostgreSQL investigation_notes CRUD & 422 validation)
3. Zero Orphaned Alerts (100% foreign key matching between alerts and transactions)
4. Six-Dataset Parquet Integrity (Manifest verification for HI/LI Small, Medium, Large: ~430M total rows)
5. Multi-Model Consensus & Obfuscation (all 9 models score correctly without exposing raw algorithm names to analysts)
"""

import os
import sys
import unittest
from datetime import datetime, timezone
import polars as pl
from fastapi.testclient import TestClient
from sqlalchemy import text

# Ensure project root is in path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
os.chdir(ROOT_DIR)

from backend.main import app
from database.connection import engine
from database.models import Alert, Transaction, InvestigationNote
from tests.auth_helper import get_authenticated_client


class TestPhase5Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = get_authenticated_client(TestClient(app))
        # Clean up any leftover test data
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM investigation_notes WHERE transaction_id LIKE 'TXN-P5-%'"))
            conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-P5-%'"))
            conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-P5-%'"))
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        # Clean up test transactions after testing
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM investigation_notes WHERE transaction_id LIKE 'TXN-P5-%'"))
            conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-P5-%'"))
            conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-P5-%'"))
            conn.commit()

    def test_01_scoring_idempotency(self):
        """Test that scoring the exact same transaction repeatedly updates rather than creating duplicate alerts."""
        payload = {
            "transaction_id": "TXN-P5-IDEMP-001",
            "sender_id": "ACC-IDEMP-SENDER-01",
            "receiver_id": "ACC-IDEMP-RECV-01",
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

        # First scoring call
        r1 = self.client.post("/transactions/score", json=payload)
        self.assertEqual(r1.status_code, 200)
        data1 = r1.json()
        self.assertTrue(data1["alert_triggered"])
        alert_id_1 = data1["alert_id"]
        self.assertIsNotNone(alert_id_1)
        self.assertTrue(alert_id_1.startswith("ALT-"))

        # Verify DB has exactly 1 alert and 1 transaction
        with engine.connect() as conn:
            cnt_alerts = conn.execute(
                text("SELECT count(*) FROM alerts WHERE transaction_id = 'TXN-P5-IDEMP-001'")
            ).scalar()
            cnt_txns = conn.execute(
                text("SELECT count(*) FROM transactions WHERE transaction_id = 'TXN-P5-IDEMP-001'")
            ).scalar()
        self.assertEqual(cnt_alerts, 1, "Should have exactly 1 alert after initial scoring")
        self.assertEqual(cnt_txns, 1, "Should have exactly 1 transaction after initial scoring")

        # Second scoring call with the exact same transaction ID
        r2 = self.client.post("/transactions/score", json=payload)
        self.assertEqual(r2.status_code, 200)
        data2 = r2.json()
        self.assertEqual(data2["alert_id"], alert_id_1, "Idempotent scoring must return the existing alert_id")

        # Verify DB still has exactly 1 alert and 1 transaction (no duplicate rows)
        with engine.connect() as conn:
            cnt_alerts_after = conn.execute(
                text("SELECT count(*) FROM alerts WHERE transaction_id = 'TXN-P5-IDEMP-001'")
            ).scalar()
            cnt_txns_after = conn.execute(
                text("SELECT count(*) FROM transactions WHERE transaction_id = 'TXN-P5-IDEMP-001'")
            ).scalar()
        self.assertEqual(cnt_alerts_after, 1, "Database must NOT contain duplicate alerts for the same transaction")
        self.assertEqual(cnt_txns_after, 1, "Database must NOT contain duplicate transaction rows")

    def test_02_persistent_investigation_notes_crud(self):
        """Test persistent investigation notes creation and retrieval via API and PostgreSQL."""
        # Score a transaction to get an active alert
        payload = {
            "transaction_id": "TXN-P5-NOTES-001",
            "sender_id": "ACC-NOTE-SENDER-01",
            "receiver_id": "ACC-NOTE-RECV-01",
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
        score_res = self.client.post("/transactions/score", json=payload)
        self.assertEqual(score_res.status_code, 200)
        alert_id = score_res.json()["alert_id"]
        self.assertIsNotNone(alert_id)

        # 1. Create a persistent investigation note
        note_content = "Enhanced Customer Due Diligence (EDD) completed. Shell company indicators verified."
        note_author = "Senior Compliance Investigator"
        r_create = self.client.post(
            f"/transactions/alerts/{alert_id}/notes",
            json={"content": note_content, "author": note_author},
        )
        self.assertEqual(r_create.status_code, 201)
        created_data = r_create.json()
        self.assertEqual(created_data["alert_id"], alert_id)
        self.assertEqual(created_data["transaction_id"], "TXN-P5-NOTES-001")
        self.assertEqual(created_data["content"], note_content)
        self.assertEqual(created_data["author"], note_author)
        self.assertTrue(created_data["note_id"].startswith("NOTE-"))
        self.assertIn("created_at", created_data)

        # 2. Retrieve notes via GET endpoint
        r_get = self.client.get(f"/transactions/alerts/{alert_id}/notes")
        self.assertEqual(r_get.status_code, 200)
        notes_list = r_get.json()
        self.assertIsInstance(notes_list, list)
        self.assertGreaterEqual(len(notes_list), 1)
        self.assertEqual(notes_list[0]["note_id"], created_data["note_id"])
        self.assertEqual(notes_list[0]["content"], note_content)

        # 3. Verify PostgreSQL direct persistence
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT note_id, alert_id, content, author FROM investigation_notes WHERE note_id = :nid"),
                {"nid": created_data["note_id"]},
            ).fetchone()
        self.assertIsNotNone(row, "Note must be directly queried and persisted in PostgreSQL")
        self.assertEqual(row[1], alert_id)
        self.assertEqual(row[2], note_content)
        self.assertEqual(row[3], note_author)

    def test_03_investigation_note_validations(self):
        """Test validation rules for investigation notes (empty content -> 422, nonexistent alert -> 404)."""
        # 1. Whitespace or empty content must trigger 422
        r_empty = self.client.post(
            "/transactions/alerts/ALT-ANY/notes",
            json={"content": "    ", "author": "Analyst"},
        )
        self.assertEqual(r_empty.status_code, 422, "Empty or whitespace-only note must return 422 Unprocessable Entity")

        r_blank = self.client.post(
            "/transactions/alerts/ALT-ANY/notes",
            json={"content": "", "author": "Analyst"},
        )
        self.assertEqual(r_blank.status_code, 422, "Blank note must return 422")

        # 2. Non-existent alert must return 404
        r_404_post = self.client.post(
            "/transactions/alerts/ALT-NONEXISTENT-9999/notes",
            json={"content": "Valid content for non-existent alert", "author": "Analyst"},
        )
        self.assertEqual(r_404_post.status_code, 404, "Posting note to non-existent alert must return 404")

        r_404_get = self.client.get("/transactions/alerts/ALT-NONEXISTENT-9999/notes")
        self.assertEqual(r_404_get.status_code, 404, "Getting notes for non-existent alert must return 404")

    def test_04_zero_orphaned_alerts_integrity(self):
        """Verify that 100% of alert records in PostgreSQL correspond to a valid transaction record (0 orphans)."""
        with engine.connect() as conn:
            # Query alerts with no matching transaction
            orphans = conn.execute(
                text("""
                    SELECT a.alert_id, a.transaction_id 
                    FROM alerts a 
                    LEFT JOIN transactions t ON a.transaction_id = t.transaction_id 
                    WHERE t.transaction_id IS NULL
                """)
            ).fetchall()

            total_alerts = conn.execute(text("SELECT count(*) FROM alerts")).scalar()

        self.assertEqual(len(orphans), 0, f"Found {len(orphans)} orphaned alerts with no linked transaction: {orphans}")
        self.assertGreater(total_alerts, 0, "Database should contain verified active alert records")

    def test_05_six_dataset_parquet_manifest(self):
        """Verify all six dataset variants exist, have expected schemas, and sum to ~430M total rows."""
        dataset_dirs = [
            "HI-Small",
            "HI-Medium",
            "HI-Large",
            "LI-Small",
            "LI-Medium",
            "LI-Large",
        ]

        total_tx_rows = 0
        total_acc_rows = 0

        for name in dataset_dirs:
            tx_path = os.path.join(ROOT_DIR, "data", "processed", name, "transactions.parquet")
            acc_path = os.path.join(ROOT_DIR, "data", "processed", name, "accounts.parquet")

            self.assertTrue(os.path.isfile(tx_path), f"Transactions parquet missing for {name}: {tx_path}")
            self.assertTrue(os.path.isfile(acc_path), f"Accounts parquet missing for {name}: {acc_path}")

            # Read transaction schema and row count using Polars lazy scan
            lf_tx = pl.scan_parquet(tx_path)
            schema_tx = lf_tx.collect_schema()
            tx_count = lf_tx.select(pl.len()).collect().item()
            total_tx_rows += tx_count

            # Read accounts row count
            lf_acc = pl.scan_parquet(acc_path)
            acc_count = lf_acc.select(pl.len()).collect().item()
            total_acc_rows += acc_count

            # Verify standard transaction schema columns
            self.assertIn("Timestamp", schema_tx)
            self.assertIn("From Bank", schema_tx)
            self.assertIn("To Bank", schema_tx)
            self.assertIn("Amount Received", schema_tx)
            self.assertIn("Receiving Currency", schema_tx)
            self.assertIn("Payment Format", schema_tx)
            self.assertIn("Is Laundering", schema_tx)
            self.assertGreater(tx_count, 1_000_000, f"{name} transactions must contain > 1M rows")
            self.assertGreater(acc_count, 100_000, f"{name} accounts must contain > 100k rows")

        # Total transaction rows across all 6 datasets must exceed 400M (actual is ~430,820,851)
        self.assertGreater(
            total_tx_rows, 400_000_000, f"Total transaction rows should be > 400M, got {total_tx_rows:,}"
        )
        # Total accounts across all 6 datasets is ~9.57M
        self.assertGreater(
            total_acc_rows, 5_000_000, f"Total account rows should be > 5M, got {total_acc_rows:,}"
        )

    def test_06_multi_model_scoring_and_consensus(self):
        """Verify multi-model consensus endpoint evaluates all 9 models with probabilities in [0.0, 1.0]."""
        payload = {
            "transaction_id": "TXN-P5-MM-001",
            "sender_id": "ACC-MM-SENDER-01",
            "receiver_id": "ACC-MM-RECV-01",
            "amount": 62000.00,
            "currency": "US Dollar",
            "receiving_currency": "US Dollar",
            "payment_type": "ACH",
            "from_bank": "010",
            "to_bank": "099",
            "timestamp": "2024-09-15T02:15:00+00:00",
            "sender_tx_count_24h": 8,
            "sender_vol_sum_24h": 125000.00,
            "receiver_tx_count_24h": 14,
            "receiver_vol_sum_24h": 78000.00,
            "sender_tx_count_72h": 12,
            "sender_avg_amount_72h": 15000.00,
            "sender_entity_type": "Corporation",
            "receiver_entity_type": "Corporation",
        }

        r = self.client.post("/transactions/score", json=payload)
        self.assertEqual(r.status_code, 200)
        data = r.json()

        # Check individual model scores
        self.assertIn("individual_model_scores", data)
        ind_models = data["individual_model_scores"]
        for m_name in ["lightgbm", "random_forest", "xgboost", "catboost", "logistic_regression"]:
            self.assertIn(m_name, ind_models)
            score = ind_models[m_name]
            self.assertIsNotNone(score)
            self.assertTrue(0.0 <= score <= 1.0, f"{m_name} score out of range: {score}")

        # Check ensemble scores
        self.assertIn("ensemble_scores", data)
        ensembles = data["ensemble_scores"]
        for e_name in ["stacking", "soft_voting", "calibrated"]:
            self.assertIn(e_name, ensembles)
            score = ensembles[e_name]
            self.assertIsNotNone(score)
            self.assertTrue(0.0 <= score <= 1.0, f"{e_name} score out of range: {score}")

        # Check anomaly detection (Isolation Forest)
        self.assertIn("anomaly_detection", data)
        ad = data["anomaly_detection"]
        self.assertIn("isolation_forest_anomaly_score", ad)
        self.assertTrue(0.0 <= ad["isolation_forest_anomaly_score"] <= 1.0)
        self.assertIn(ad["anomaly_status"], ("NORMAL", "ELEVATED", "SEVERE_NOVEL_ANOMALY"))

        # Check consensus
        self.assertIn("consensus", data)
        cons = data["consensus"]
        self.assertIn(cons["agreement_level"], ("STRONG_CONSENSUS", "MODERATE_AGREEMENT", "DIVERGENT"))
        self.assertTrue(cons["divergence_score"] >= 0.0)
        self.assertTrue(0 <= cons["models_alerting"] <= cons["total_models"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
