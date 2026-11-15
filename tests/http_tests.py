"""
HTTP test suite for TraceX Sentinel Transaction API.
Hits live server at http://127.0.0.1:8000
Uses only stdlib urllib — no httpx/requests needed.
"""
import json
import sys
import urllib.request
import urllib.error
from urllib.request import Request

BASE = "http://127.0.0.1:8000"
PASS = "PASS"
FAIL = "FAIL"
results = []

def req(method, path, body=None):
    url = BASE + path
    data = json.dumps(body).encode() if body else None
    headers = {"Content-Type": "application/json"} if data else {}
    r = Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

def check(label, condition, detail=""):
    s = PASS if condition else FAIL
    results.append((s, label, detail))
    icon = "✅" if condition else "❌"
    extra = f"  →  {detail}" if detail else ""
    print(f"  {icon} {s}  {label}{extra}")

print("\n" + "="*65)
print("  TraceX Sentinel 2.0 — Live HTTP Test Suite")
print("="*65)

# ─── 0. Cleanup from prior runs ──────────────────────────────────────────────
for tid in ["TXN-TEST-001", "TXN-TEST-002"]:
    req("DELETE", f"/transactions/{tid}")

# ─── 1. Health Checks ────────────────────────────────────────────────────────
print("\n[1] Health Checks")
sc, body = req("GET", "/")
check("GET /  →  200 OK", sc == 200, f"status={sc}")
check("Root status = 'running'", body.get("status") == "running", str(body))

sc, body = req("GET", "/health")
check("GET /health  →  200 OK", sc == 200)
check("Health status = 'healthy'", body.get("status") == "healthy")

sc, body = req("GET", "/health/database")
check("GET /health/database  →  200 OK", sc == 200, str(body))

# ─── 2. POST /transactions — Create ──────────────────────────────────────────
print("\n[2] POST /transactions — Create")
payload = {
    "transaction_id": "TXN-TEST-001",
    "sender_id": "ACC-SENDER-999",
    "receiver_id": "ACC-RECV-888",
    "amount": "75000.50",
    "currency": "inr",         # lowercase — validator should uppercase
    "timestamp": "2024-06-15T14:30:00+05:30",
    "payment_type": "neft",   # lowercase — validator should uppercase
}
sc, body = req("POST", "/transactions/", payload)
check("POST /transactions/  →  201 Created", sc == 201, f"status={sc}, body={body}")
check("currency uppercased to 'INR'", body.get("currency") == "INR", body.get("currency"))
check("payment_type uppercased to 'NEFT'", body.get("payment_type") == "NEFT", body.get("payment_type"))
check("amount = '75000.50'", str(body.get("amount")) == "75000.50", str(body.get("amount")))

# ─── 3. POST — Duplicate ID ──────────────────────────────────────────────────
print("\n[3] POST /transactions — Duplicate ID → 409 Conflict")
sc, body = req("POST", "/transactions/", payload)
check("Duplicate transaction_id  →  409 Conflict", sc == 409, f"status={sc}")
check("Response has 'detail' field", "detail" in body)

# ─── 4. POST — Validation Errors ─────────────────────────────────────────────
print("\n[4] POST /transactions — Validation Errors")
sc, _ = req("POST", "/transactions/", {**payload, "transaction_id": "TXN-VAL-01", "amount": -500})
check("Negative amount  →  422 Unprocessable", sc == 422, f"status={sc}")

sc, _ = req("POST", "/transactions/", {"transaction_id": "TXN-VAL-02"})
check("Missing required fields  →  422 Unprocessable", sc == 422, f"status={sc}")

sc, _ = req("POST", "/transactions/", {**payload, "transaction_id": "TXN-VAL-03", "amount": 0})
check("Zero amount  →  422 Unprocessable (must be > 0)", sc == 422, f"status={sc}")

# ─── 5. GET /transactions/{id} ───────────────────────────────────────────────
print("\n[5] GET /transactions/{id}")
sc, body = req("GET", "/transactions/TXN-TEST-001")
check("GET existing  →  200 OK", sc == 200, f"status={sc}")
check("Returned correct transaction_id", body.get("transaction_id") == "TXN-TEST-001")

sc, body = req("GET", "/transactions/TXN-NOT-EXIST-XYZ")
check("GET non-existent  →  404 Not Found", sc == 404, f"status={sc}")

# ─── 6. GET /transactions — List & Pagination ────────────────────────────────
print("\n[6] GET /transactions — List & Pagination")
# Insert second transaction for pagination
payload2 = {
    "transaction_id": "TXN-TEST-002",
    "sender_id": "ACC-SENDER-100",
    "receiver_id": "ACC-RECV-200",
    "amount": "1000.00",
    "currency": "USD",
    "timestamp": "2024-07-01T09:00:00+00:00",
    "payment_type": "WIRE",
}
req("POST", "/transactions/", payload2)

sc, body = req("GET", "/transactions/")
check("GET /transactions/  →  200 OK", sc == 200)
check("Returns a JSON list", isinstance(body, list))
check("At least 2 records returned", len(body) >= 2, f"got {len(body)}")

sc, body = req("GET", "/transactions/?skip=0&limit=1")
check("limit=1 returns exactly 1 record", sc == 200 and len(body) == 1, f"got {len(body)}")

sc, _ = req("GET", "/transactions/?limit=200")
check("limit=200 (> max 100)  →  422", sc == 422, f"status={sc}")

sc, _ = req("GET", "/transactions/?skip=-5")
check("skip=-5 (negative)  →  422", sc == 422, f"status={sc}")

# ─── 7. DELETE /transactions/{id} ────────────────────────────────────────────
print("\n[7] DELETE /transactions/{id}")
sc, body = req("DELETE", "/transactions/TXN-TEST-001")
check("DELETE existing  →  200 OK", sc == 200, f"status={sc}")
check("Response message contains 'deleted'", "deleted" in body.get("message", "").lower(), body.get("message"))
check("Response has correct transaction_id", body.get("transaction_id") == "TXN-TEST-001")

sc, _ = req("GET", "/transactions/TXN-TEST-001")
check("Deleted record  →  404 on GET", sc == 404)

sc, body = req("DELETE", "/transactions/TXN-NOT-EXIST-XYZ")
check("DELETE non-existent  →  404 Not Found", sc == 404, f"status={sc}")

# Cleanup
req("DELETE", "/transactions/TXN-TEST-002")

# ─── Summary ─────────────────────────────────────────────────────────────────
print("\n" + "="*65)
print("  FINAL RESULTS")
print("="*65)
passed = sum(1 for s, _, _ in results if s == PASS)
failed = sum(1 for s, _, _ in results if s == FAIL)
print(f"  Total: {len(results)}   Passed: {passed}   Failed: {failed}")
print("="*65)
sys.exit(0 if failed == 0 else 1)

