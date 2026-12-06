# TraceX Sentinel 2.0 — V4 Final Live Smoke Test Report

**Date:** December 6, 2026  
**Final Status:** **`V4 LIVE SMOKE TEST PARTIALLY COMPLETE`**  
*(All backend, live `/health`, non-mutating `/transactions/score`, threshold, `v3` rollback, and served frontend bundle checks passed; interactive Chrome browser verification of authenticated `/diagnostics` and `/monitoring` routes could not execute because Chrome remote debugging was unavailable.)*

---

## 1. Backend Health & Service Verification
- **Live HTTP `GET http://127.0.0.1:8000/health`:** `200 OK` — `{"status":"healthy","application":"TraceX Sentinel","version":"2.0.0"}`
- **Live HTTP `GET http://127.0.0.1:8000/health/database`:** `200 OK` — `{"status":"connected","database":"tracex_sentinel"}`

---

## 2. Active Model Version, Artifacts, Weights & Thresholds
Verified via `AMLScoringService()`:
- **Active Model Version:** `clean_supervised_trio_v4`
- **Artifacts Loaded:**
  - `random_forest_aml_v4.joblib` (`20` features, classes `[0, 1]`, weight **`0.65`**)
  - `lightgbm_aml_v4.joblib` (`20` features, classes `[0, 1]`, weight **`0.30`**)
  - `logistic_baseline_v4.joblib` (`20` features, classes `[0, 1]`, weight **`0.05`**)
- **Active Thresholds:**
  - **Priority Threshold ($\tau_{\text{alert}}$):** **`0.3468`**
  - **Surveillance Threshold ($\tau_{\text{surv}}$):** **`0.0888`**

---

## 3. Non-Mutating Sample Scoring & Threshold Boundary Verification
- **Existing DB Sample Scored (`POST /transactions/score` on `TXN-SAMPLE-001`):**
  - HTTP Status: **`200 OK`**
  - `risk_score`: **`0.0622`**
  - `risk_category`: **`MEDIUM`**
  - `alert_triggered`: **`False`** (`alert_threshold: 0.3468`)
  - `model_version`: **`clean_supervised_trio_v4`**
  - `top_risk_factors`: `5` TreeSHAP attributions returned
  - **Database Integrity:** Row counts before and after remained identical (`127` transactions, `5` alerts — zero records inserted or modified).
- **In-Memory Threshold Boundary Checks (Zero DB Writes):**
  - `0.0443` $\to$ `LOW` | `0.0444` $\to$ `MEDIUM`
  - `0.0887` $\to$ `MEDIUM` | `0.0888` $\to$ `HIGH`
  - `0.3467` $\to$ `HIGH` | `0.3468` $\to$ `CRITICAL`

---

## 4. Frontend Verification
- **Live HTTP `GET http://127.0.0.1:5173/`:** `200 OK` (served Vite production preview).
- **Served Production Bundle Inspection (`frontend/dist/assets/index-*.js`):** Verified bundle contains `clean_supervised_trio_v4`, `0.3468`, `0.0888`, `0.3138`, `LightGBM v4`, and `Random Forest Classifier (v4)` (matching backend `v4` with zero version mismatch).
- **Interactive Browser Check:** **NOT PERFORMED** — Chrome DevTools connection failed (`DevToolsActivePort` missing / remote debugging not enabled), and `/diagnostics` and `/monitoring` are protected behind `/login` + 2FA OTP.

---

## 5. V3 Rollback Artifact Status
All four `v3` backup files in `artifacts/models/rollback_v3/` remain intact with verified SHA-256 prefixes:
- `random_forest_aml_v3.joblib`: `exists=True` (`f3daf369dc621a13...`)
- `lightgbm_aml_v3.joblib`: `exists=True` (`4edefd86635451d4...`)
- `lightgbm_aml_v3.txt`: `exists=True` (`47b1becad8593037...`)
- `logistic_baseline_v3.joblib`: `exists=True` (`2d9d4180bc9843ec...`)

---

## 6. Checks Summary & Required Manual Browser Checks

| Check | Status |
| :--- | :---: |
| Backend `/health` & `/health/database` (`127.0.0.1:8000`) | **PASSED** |
| `clean_supervised_trio_v4` loading, weights (`0.65/0.30/0.05`), 20 features | **PASSED** |
| Thresholds (`0.3468` Priority, `0.0888` Surveillance) & boundary mapping | **PASSED** |
| Non-mutating `POST /transactions/score` (`TXN-SAMPLE-001`, 0 DB writes) | **PASSED** |
| Frontend HTTP `127.0.0.1:5173/` (`200 OK`) & served JS bundle `v4` metadata | **PASSED** |
| `v3` rollback backup artifacts intact | **PASSED** |
| Live Chrome rendering of authenticated `/diagnostics` & `/monitoring` | **NOT PERFORMED (Manual Check Required)** |

### Manual Browser Checks Still Required
1. Open `http://127.0.0.1:5173/login` in a browser and complete login + 2FA OTP.
2. Navigate to `/diagnostics` and visually confirm `clean_supervised_trio_v4`, `ACTIVE` status on the 3 `v4` cards, thresholds `0.3468` / `0.0888`, and test metrics (`PR-AUC 0.3138`, `ROC-AUC 0.9828`).
3. Navigate to `/monitoring` and confirm the simulator description reads `Clean Supervised Trio v4` (`LightGBM v4 30%`) and renders a valid Risk Index on submission.
