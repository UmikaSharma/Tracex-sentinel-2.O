"""
Test Suite for TraceX Sentinel 2.0 — Phase 3: Real-Time AML Scoring API.

Covers:
1. Model loading and initialization
2. POST /transactions/score with low-risk scenario (score < 0.1262, alert_triggered=False)
3. POST /transactions/score with high-risk scenario (score >= 0.1262, alert_triggered=True)
4. Mathematical SHAP top risk factors explanation
5. Cold-start / missing history limitations reporting
6. Pydantic input validation (negative amount, missing fields -> 422)
7. Alert persistence in PostgreSQL (verifying alerts table)
8. Alert inspection and lifecycle API (GET /alerts, GET /alerts/{id}, PATCH /alerts/{id}/status)
"""

import json
import os
import sys
from datetime import datetime, timezone

# Ensure project root is in sys.path
sys.path.insert(0, r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")
os.chdir(r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")

from fastapi.testclient import TestClient
from sqlalchemy import text
from backend.main import app
from database.connection import engine
from backend.services.aml_scorer import AMLScoringService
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


print("\n" + "=" * 70)
print("  TraceX Sentinel 2.0 — Phase 3 AML Real-Time Scoring Test Suite")
print("=" * 70)

# ─── 0. Cleanup any previous test data ─────────────────────────────────────────
with engine.connect() as conn:
    conn.execute(text("DELETE FROM alerts WHERE transaction_id LIKE 'TXN-AML-TEST-%'"))
    conn.execute(text("DELETE FROM transactions WHERE transaction_id LIKE 'TXN-AML-TEST-%'"))
    conn.commit()

# ─── 1. Model Loading & Service Verification ──────────────────────────────────
print("\n[1] AML Model Loading & Initialization")
try:
    scorer = AMLScoringService()
    check("Champion model loads successfully", scorer.model is not None)
    check("Feature schema loaded (20 features)", len(scorer.schema.get("features", [])) == 20, f"{len(scorer.schema.get('features', []))} features")
    check("Alert threshold set correctly", scorer.alert_threshold > 0.0, f"threshold={scorer.alert_threshold}")
    check("Model version identifier matches", scorer.model_version == "clean_supervised_trio_v4")
except Exception as e:
    check("AMLScoringService initialization", False, str(e))

# ─── 2. Low-Risk Benign Transaction Scoring ───────────────────────────────────
print("\n[2] Low-Risk Benign Transaction Scoring")
low_risk_payload = {
    "transaction_id": "TXN-AML-TEST-LOW-01",
    "sender_id": "ACC-BENIGN-001",
    "receiver_id": "ACC-BENIGN-002",
    "amount": 125.50,
    "currency": "US Dollar",
    "timestamp": "2024-09-15T11:30:00+00:00",
    "payment_type": "Cheque",
    "from_bank": "001",
    "to_bank": "001",
    "sender_tx_count_24h": 1,
    "sender_vol_sum_24h": 125.50,
    "receiver_tx_count_24h": 1,
    "receiver_vol_sum_24h": 125.50,
    "sender_tx_count_72h": 2,
    "sender_avg_amount_72h": 100.00
}

r = client.post("/transactions/score", json=low_risk_payload)
check("Low-risk POST /transactions/score returns 200", r.status_code == 200, f"got {r.status_code}")
res_low = r.json()
check("Low-risk score < threshold", res_low["risk_score"] < res_low["alert_threshold"], f"score={res_low['risk_score']}")
check("Low-risk category is LOW or MEDIUM", res_low["risk_category"] in ("LOW", "MEDIUM"), f"category={res_low['risk_category']}")
check("Low-risk alert_triggered is False", res_low["alert_triggered"] is False)
check("Low-risk alert_id is None (no alert created)", res_low["alert_id"] is None)

# ─── 3. High-Risk Suspicious Transaction Scoring ──────────────────────────────
print("\n[3] High-Risk Suspicious Transaction Scoring")
high_risk_payload = {
    "transaction_id": "TXN-AML-TEST-HIGH-01",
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

r = client.post("/transactions/score", json=high_risk_payload)
check("High-risk POST /transactions/score returns 200", r.status_code == 200, f"got {r.status_code}")
res_high = r.json()
check("High-risk score >= threshold", res_high["risk_score"] >= res_high["alert_threshold"], f"score={res_high['risk_score']}")
check("High-risk category is HIGH or CRITICAL", res_high["risk_category"] in ("HIGH", "CRITICAL"), f"category={res_high['risk_category']}")
check("High-risk alert_triggered is True", res_high["alert_triggered"] is True)
check("High-risk alert_id is generated", res_high["alert_id"] is not None and res_high["alert_id"].startswith("ALT-"), f"alert_id={res_high['alert_id']}")
check("Top risk factors populated via SHAP", len(res_high["top_risk_factors"]) > 0, f"{len(res_high['top_risk_factors'])} factors")
top_feat_names = [f["feature"] for f in res_high["top_risk_factors"]]
check("Top factors contain key velocity/amount/currency drivers", any(f in top_feat_names for f in ["sender_tx_count_24h", "payment_format_code", "log_amount_paid", "is_cross_currency"]), str(top_feat_names))

# ─── 4. Cold-Start / Limitations Reporting ────────────────────────────────────
print("\n[4] Cold-Start Limitations Reporting")
cold_start_payload = {
    "transaction_id": "TXN-AML-TEST-COLD-01",
    "sender_id": "ACC-BRAND-NEW-SENDER",
    "receiver_id": "ACC-BRAND-NEW-RECEIVER",
    "amount": 5000.00,
    "currency": "US Dollar",
    "timestamp": "2024-09-15T15:00:00+00:00",
    "payment_type": "Wire"
}
r = client.post("/transactions/score", json=cold_start_payload)
check("Cold-start scoring returns 200", r.status_code == 200)
res_cold = r.json()
check("Limitations list contains cold-start history notes", len(res_cold["limitations"]) >= 2, f"limitations count={len(res_cold['limitations'])}")
check("Limitations explicitly explain sender 72h window missing in DB", any("sender" in lim.lower() for lim in res_cold["limitations"]))

# ─── 5. Pydantic Input Validation & Safety ────────────────────────────────────
print("\n[5] Input Validation & Safety")
# 5.1 Negative amount
r_neg = client.post("/transactions/score", json={
    "transaction_id": "TXN-INV-01",
    "sender_id": "ACC-1",
    "receiver_id": "ACC-2",
    "amount": -50.00,
    "currency": "US Dollar",
    "timestamp": "2024-09-15T12:00:00+00:00",
    "payment_type": "ACH"
})
check("Negative amount returns 422 Unprocessable Entity", r_neg.status_code == 422, f"got {r_neg.status_code}")

# 5.2 Missing required field (timestamp)
r_miss = client.post("/transactions/score", json={
    "transaction_id": "TXN-INV-02",
    "sender_id": "ACC-1",
    "receiver_id": "ACC-2",
    "amount": 50.00,
    "currency": "US Dollar",
    "payment_type": "ACH"
})
check("Missing required field returns 422", r_miss.status_code == 422, f"got {r_miss.status_code}")

# ─── 6. Alert Persistence in PostgreSQL ───────────────────────────────────────
print("\n[6] Alert Persistence in PostgreSQL")
persisted_alert_id = res_high["alert_id"]
with engine.connect() as conn:
    row = conn.execute(
        text("SELECT alert_id, transaction_id, risk_score, risk_category, alert_triggered, reasons, review_status FROM alerts WHERE alert_id = :aid"),
        {"aid": persisted_alert_id}
    ).fetchone()

check("Alert found in PostgreSQL alerts table", row is not None)
if row:
    check("DB alert_id matches response", row[0] == persisted_alert_id)
    check("DB transaction_id matches", row[1] == "TXN-AML-TEST-HIGH-01")
    check("DB risk_score matches response", round(float(row[2]), 4) == round(res_high["risk_score"], 4))
    check("DB alert_triggered is True", row[4] is True)
    check("DB review_status defaults to PENDING", row[6] == "PENDING")
    reasons_json = json.loads(row[5])
    check("DB reasons field contains valid JSON risk factors", isinstance(reasons_json, list) and len(reasons_json) > 0)

# ─── 7. Alert Investigation & Management API ──────────────────────────────────
print("\n[7] Alert Inspection & Status Updates")
# 7.1 List alerts
r_alerts = client.get("/transactions/alerts?limit=10")
check("GET /transactions/alerts returns 200", r_alerts.status_code == 200)
alerts_list = r_alerts.json()
check("Persisted alert present in alerts list", any(a["alert_id"] == persisted_alert_id for a in alerts_list))

# 7.2 Get single alert
r_single = client.get(f"/transactions/alerts/{persisted_alert_id}")
check("GET /transactions/alerts/{id} returns 200", r_single.status_code == 200)
single_alert = r_single.json()
check("Single alert returns correct transaction_id", single_alert["transaction_id"] == "TXN-AML-TEST-HIGH-01")

# 7.3 Update alert status to REVIEWED
r_patch = client.patch(
    f"/transactions/alerts/{persisted_alert_id}/status",
    json={"review_status": "REVIEWED"}
)
check("PATCH /transactions/alerts/{id}/status returns 200", r_patch.status_code == 200)
check("Review status updated to REVIEWED", r_patch.json()["review_status"] == "REVIEWED")

# Verify in DB
with engine.connect() as conn:
    updated_status = conn.execute(
        text("SELECT review_status FROM alerts WHERE alert_id = :aid"),
        {"aid": persisted_alert_id}
    ).scalar()
check("DB review_status updated to REVIEWED", updated_status == "REVIEWED")

# 7.4 Non-existent alert returns 404
r_404 = client.get("/transactions/alerts/ALT-NONEXISTENT")
check("Non-existent alert returns 404", r_404.status_code == 404)

# ─── Summary ──────────────────────────────────────────────────────────────────
print("\n" + "=" * 70)
print("  PHASE 3 TEST RESULTS SUMMARY")
print("=" * 70)
passed_count = sum(1 for status, _, _ in results if status == PASS)
failed_count = sum(1 for status, _, _ in results if status == FAIL)
for status, label, detail in results:
    extra = f"  →  {detail}" if detail else ""
    print(f"  {status}  {label}{extra}")

print("=" * 70)
print(f"  TOTAL: {len(results)} | PASSED: {passed_count} | FAILED: {failed_count}")
print("=" * 70)

if failed_count > 0:
    sys.exit(1)
