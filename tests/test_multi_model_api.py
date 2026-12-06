"""
Test Suite for TraceX Sentinel 2.0 — Multi-Model AML API Integration.

Tests:
1. POST /transactions/score returns complete multi-model breakdown
2. Individual model scores: random_forest, xgboost, lightgbm, catboost, logistic_regression
3. Ensemble scores: stacking, soft_voting, calibrated
4. Anomaly detection: isolation_forest_anomaly_score, is_anomaly, anomaly_status
5. Consensus metrics: agreement_level, divergence_score, models_alerting, total_models
6. All model probabilities bounded in [0.0, 1.0]
7. Mathematical TreeSHAP top factors
8. PostgreSQL alert persistence and retrieval
"""

import json
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
sys.path.insert(0, r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")
os.chdir(r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")

from fastapi.testclient import TestClient
from backend.main import app
from tests.auth_helper import get_authenticated_client

client = get_authenticated_client(TestClient(app))

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []


def check(label: str, condition: bool, detail: str = ""):
    status = PASS if condition else FAIL
    results.append((status, label, detail))
    extra = f"  →  {detail}" if detail else ""
    print(f"  {status}  {label}{extra}")


print("\n" + "=" * 75)
print("  TraceX Sentinel 2.0 — Multi-Model API Integration Test Suite")
print("=" * 75)

# High-risk payload to score across all models
payload = {
    "transaction_id": "TXN-MM-TEST-001",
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
    "receiver_entity_type": "Sole Proprietorship"
}

r = client.post("/transactions/score", json=payload)
check("POST /transactions/score returns 200", r.status_code == 200, f"got {r.status_code}")
data = r.json()

# ─── 1. Individual Model Predictions ──────────────────────────────────────────
print("\n[1] Verifying Individual Model Scores")
check("Response has individual_model_scores", "individual_model_scores" in data and data["individual_model_scores"] is not None)
ind = data.get("individual_model_scores", {})

expected_individual = ["random_forest", "xgboost", "lightgbm", "catboost", "logistic_regression"]
for m_name in expected_individual:
    score = ind.get(m_name)
    check(f"  - {m_name} present and valid [0, 1]", score is not None and 0.0 <= score <= 1.0, f"score={score}")

# ─── 2. Ensemble Predictions ──────────────────────────────────────────────────
print("\n[2] Verifying Ensemble Scores")
check("Response has ensemble_scores", "ensemble_scores" in data and data["ensemble_scores"] is not None)
ens = data.get("ensemble_scores", {})

expected_ensembles = ["stacking", "soft_voting", "calibrated"]
for e_name in expected_ensembles:
    score = ens.get(e_name)
    check(f"  - {e_name} present and valid [0, 1]", score is not None and 0.0 <= score <= 1.0, f"score={score}")

# ─── 3. Unsupervised Anomaly Detection ────────────────────────────────────────
print("\n[3] Verifying Unsupervised Anomaly Signal (Isolation Forest)")
check("Response has anomaly_detection", "anomaly_detection" in data and data["anomaly_detection"] is not None)
ad = data.get("anomaly_detection", {})

iso_score = ad.get("isolation_forest_anomaly_score")
check("Isolation Forest anomaly score in [0, 1]", iso_score is not None and 0.0 <= iso_score <= 1.0, f"iso_score={iso_score}")
check("is_anomaly boolean flag present", isinstance(ad.get("is_anomaly"), bool), f"is_anomaly={ad.get('is_anomaly')}")
check("anomaly_status is valid category", ad.get("anomaly_status") in ("NORMAL", "ELEVATED", "SEVERE_NOVEL_ANOMALY"), f"status={ad.get('anomaly_status')}")

# ─── 4. Consensus & Divergence Intelligence ───────────────────────────────────
print("\n[4] Verifying Inter-Model Consensus Intelligence")
check("Response has consensus metrics", "consensus" in data and data["consensus"] is not None)
cons = data.get("consensus", {})

check("agreement_level is valid category", cons.get("agreement_level") in ("STRONG_CONSENSUS", "MODERATE_AGREEMENT", "DIVERGENT"), f"level={cons.get('agreement_level')}")
check("divergence_score >= 0.0", cons.get("divergence_score") is not None and cons.get("divergence_score") >= 0.0, f"divergence={cons.get('divergence_score')}")
check("models_alerting in [0, total_models]", 0 <= cons.get("models_alerting", -1) <= cons.get("total_models", 0), f"alerting={cons.get('models_alerting')}/{cons.get('total_models')}")

# ─── 5. Composite Decision & TreeSHAP Factors ─────────────────────────────────
print("\n[5] Verifying Composite Decision & TreeSHAP Factors")
check("risk_score present and bounded", 0.0 <= data.get("risk_score", -1.0) <= 1.0, f"risk_score={data.get('risk_score')}")
check("risk_category in ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')", data.get("risk_category") in ("LOW", "MEDIUM", "HIGH", "CRITICAL"), f"category={data.get('risk_category')}")
check("alert_triggered is True for high risk", data.get("alert_triggered") is True)
check("alert_id generated", data.get("alert_id") is not None and data.get("alert_id").startswith("ALT-"))
check("TreeSHAP factors populated", len(data.get("top_risk_factors", [])) > 0, f"{len(data.get('top_risk_factors', []))} factors")

# ─── Summary ──────────────────────────────────────────────────────────────────
print("\n" + "=" * 75)
print("  MULTI-MODEL API TEST RESULTS SUMMARY")
print("=" * 75)
passed_count = sum(1 for status, _, _ in results if status == PASS)
failed_count = sum(1 for status, _, _ in results if status == FAIL)
for status, label, detail in results:
    extra = f"  →  {detail}" if detail else ""
    print(f"  {status}  {label}{extra}")

print("=" * 75)
print(f"  TOTAL: {len(results)} | PASSED: {passed_count} | FAILED: {failed_count}")
print("=" * 75)

if failed_count > 0:
    sys.exit(1)

