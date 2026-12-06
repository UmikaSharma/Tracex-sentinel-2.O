"""
Full CRUD test suite for TraceX Sentinel Transaction API.
Uses FastAPI TestClient — no running server needed.
Runs real PostgreSQL queries via the actual DB connection.
"""

import sys
import os

# Project root mein set karo taaki imports kaam karein
sys.path.insert(0, r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")
os.chdir(r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")

from fastapi.testclient import TestClient
from backend.main import app
from tests.auth_helper import get_authenticated_client

client = get_authenticated_client(TestClient(app))

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []

def check(label, condition, detail=""):
    status = PASS if condition else FAIL
    results.append((status, label, detail))
    print(f"  {status}  {label}" + (f"  →  {detail}" if detail else ""))


print("\n" + "="*65)
print("  TraceX Sentinel 2.0 — Transaction CRUD Test Suite")
print("="*65)

# ─── 0. Setup — ensure clean state ───────────────────────────────────────────
# Delete test transaction if it already exists from a previous run
client.delete("/transactions/TXN-TEST-001")
client.delete("/transactions/TXN-TEST-002")

# ─── 1. Health Checks ────────────────────────────────────────────────────────
print("\n[1] Health Checks")
r = client.get("/")
check("Root endpoint returns 200", r.status_code == 200)
check("Root has 'running' status", r.json().get("status") == "running")

r = client.get("/health")
check("Health endpoint returns 200", r.status_code == 200)
check("Health reports 'healthy'", r.json().get("status") == "healthy")

r = client.get("/health/database")
db_connected = r.status_code == 200
check("Database health check", db_connected, r.json())

# ─── 2. POST /transactions — Create ──────────────────────────────────────────
print("\n[2] POST /transactions — Create Transaction")
payload = {
    "transaction_id": "TXN-TEST-001",
    "sender_id": "ACC-SENDER-999",
    "receiver_id": "ACC-RECV-888",
    "amount": "75000.50",
    "currency": "inr",          # deliberately lowercase — validator should uppercase
    "timestamp": "2024-06-15T14:30:00+05:30",
    "payment_type": "neft",     # deliberately lowercase — validator should uppercase
}
r = client.post("/transactions/", json=payload)
check("Create transaction returns 201", r.status_code == 201, f"got {r.status_code}")
if r.status_code == 201:
    data = r.json()
    check("transaction_id correct", data["transaction_id"] == "TXN-TEST-001")
    check("currency uppercased by validator", data["currency"] == "INR", f"got {data['currency']}")
    check("payment_type uppercased by validator", data["payment_type"] == "NEFT", f"got {data['payment_type']}")
    check("amount correct", str(data["amount"]) == "75000.50", f"got {data['amount']}")
else:
    print(f"    Response body: {r.text}")

# ─── 3. POST /transactions — Duplicate ID ────────────────────────────────────
print("\n[3] POST /transactions — Duplicate transaction_id")
r = client.post("/transactions/", json=payload)
check("Duplicate ID returns 409 Conflict", r.status_code == 409, f"got {r.status_code}")
if r.status_code == 409:
    check("409 has 'detail' field", "detail" in r.json())

# ─── 4. POST /transactions — Validation errors ───────────────────────────────
print("\n[4] POST /transactions — Input Validation")
bad_amount = {**payload, "transaction_id": "TXN-VAL-001", "amount": -500}
r = client.post("/transactions/", json=bad_amount)
check("Negative amount returns 422", r.status_code == 422, f"got {r.status_code}")

missing_field = {"transaction_id": "TXN-VAL-002", "sender_id": "X"}
r = client.post("/transactions/", json=missing_field)
check("Missing required fields returns 422", r.status_code == 422, f"got {r.status_code}")

# ─── 5. GET /transactions/{id} — Retrieve one ────────────────────────────────
print("\n[5] GET /transactions/{id} — Get Single Transaction")
r = client.get("/transactions/TXN-TEST-001")
check("Get existing transaction returns 200", r.status_code == 200, f"got {r.status_code}")
if r.status_code == 200:
    check("Returned correct transaction_id", r.json()["transaction_id"] == "TXN-TEST-001")

r = client.get("/transactions/TXN-DOES-NOT-EXIST-XYZ")
check("Get non-existent transaction returns 404", r.status_code == 404, f"got {r.status_code}")

# ─── 6. GET /transactions — List with pagination ─────────────────────────────
print("\n[6] GET /transactions — List & Pagination")

# Insert a second transaction for pagination test
payload2 = {
    "transaction_id": "TXN-TEST-002",
    "sender_id": "ACC-SENDER-100",
    "receiver_id": "ACC-RECV-200",
    "amount": "1000.00",
    "currency": "USD",
    "timestamp": "2024-07-01T09:00:00+00:00",
    "payment_type": "WIRE",
}
client.post("/transactions/", json=payload2)

r = client.get("/transactions/")
check("List transactions returns 200", r.status_code == 200)
check("Returns a list", isinstance(r.json(), list))

r = client.get("/transactions/?skip=0&limit=1")
check("Pagination limit=1 returns exactly 1 record", len(r.json()) == 1, f"got {len(r.json())}")

r = client.get("/transactions/?skip=0&limit=200")
check("limit > 100 returns 422 (enforced max)", r.status_code == 422, f"got {r.status_code}")

r = client.get("/transactions/?skip=-1")
check("Negative skip returns 422", r.status_code == 422, f"got {r.status_code}")

# ─── 7. DELETE /transactions/{id} ────────────────────────────────────────────
print("\n[7] DELETE /transactions/{id}")
r = client.delete("/transactions/TXN-TEST-001")
check("Delete existing transaction returns 200", r.status_code == 200, f"got {r.status_code}")
if r.status_code == 200:
    check("Delete response has success message", "deleted" in r.json().get("message", "").lower())
    check("Delete response has transaction_id", r.json().get("transaction_id") == "TXN-TEST-001")

# Verify it's actually gone
r = client.get("/transactions/TXN-TEST-001")
check("Deleted transaction returns 404 on GET", r.status_code == 404)

# Delete non-existent
r = client.delete("/transactions/TXN-DOES-NOT-EXIST-XYZ")
check("Delete non-existent returns 404", r.status_code == 404, f"got {r.status_code}")

# Cleanup second test transaction
client.delete("/transactions/TXN-TEST-002")

# ─── Summary ─────────────────────────────────────────────────────────────────
print("\n" + "="*65)
print("  RESULTS SUMMARY")
print("="*65)
passed = sum(1 for s, _, _ in results if s == PASS)
failed = sum(1 for s, _, _ in results if s == FAIL)
for s, label, detail in results:
    print(f"  {s}  {label}" + (f"  →  {detail}" if detail else ""))
print(f"\n  Total: {len(results)}  |  Passed: {passed}  |  Failed: {failed}")
print("="*65)

sys.exit(0 if failed == 0 else 1)

