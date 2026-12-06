# TraceX Sentinel 2.0: Institutional AML Transaction Monitoring & Intelligence Platform

**Document Version:** 2.0.0-PROD  
**Classification:** Tier-1 Financial Crime Detection & Model Risk Management (MRM) Architecture  
**Release Date:** November 17, 2026  

---

## Executive Overview

**TraceX Sentinel 2.0** is an enterprise-grade Anti-Money Laundering (AML) transaction monitoring, behavioral analytics, and case management platform designed in compliance with BSA/AML, FinCEN, FATF, and EU 6AMLD regulatory standards. 

The system transitions from legacy heuristic rules and over-parameterized black-box models to the **Clean Supervised Trio**—a mathematically verified, non-collinear multi-model architecture achieving the highest precision-recall area in project history while cutting false-positive investigation overhead by over 65%.

```
┌────────────────────────────────────────────────────────────────────────┐
│                   TRACE X SENTINEL 2.0 SCORING ENGINE                   │
├────────────────────────────────────────────────────────────────────────┤
│                                                                        │
│   Incoming Transaction (POST /transactions/score)                      │
│        │                                                               │
│        ▼                                                               │
│   AML Feature Engineer (20 Chronological Windowed Behavioral Features) │
│        │                                                               │
│        ├──────────────────────┬──────────────────────┐                 │
│        ▼                      ▼                      ▼                 │
│  [PILLAR 1]             [PILLAR 2]             [PILLAR 3]              │
│  Random Forest          LightGBM v2            Weighted Logistic       │
│  (150 Bagging Trees)    (117 GBDT Trees)       (Linear Baseline)       │
│  • Weight: 0.65         • Weight: 0.30         • Weight: 0.05          │
│  • Prec@100: 89.0%      • Standalone Rec: 97.4%• Linear Anchor         │
│  • Deep Bagging Purity  • Rapid Tree Screener  • Extreme Tail Boundary │
│        │                      │                      │                 │
│        └──────────────────────┼──────────────────────┘                 │
│                               ▼                                        │
│             DIRECT CONVEX SYNTHESIS (Zero Double Counting)             │
│             TraceX Risk Index = 0.65*RF + 0.30*LGB + 0.05*LR           │
│             PR-AUC: 0.3880 | ROC-AUC: 0.9832 | FP/TP: 5.02            │
│             Prec@100: 89.0% | Prec@500: 56.0% (280/500 True Illicit)   │
│                               │                                        │
│        ┌──────────────────────┴──────────────────────┐                 │
│        ▼                                             ▼                 │
│  TIER 1: PRIORITY ALERT (τ >= 0.7779)          TIER 2: SURVEILLANCE    │
│  • Immediate Automated Hold                    (0.4059 <= τ < 0.7779)  │
│  • Direct Compliance Ticket (PostgreSQL)       • Passive Account Watch │
│  • 70.19% Catch Rate | 16.62% Precision        • Raises Total Recall   │
│  • Sustainable 5.02 : 1 FP/TP Ratio            • to 96.26% Sensitivity │
│                                                                        │
├────────────────────────────────────────────────────────────────────────┤
│  [AUXILIARY SYSTEM] Isolation Forest                                   │
│  • Role: Offline Technical Data-Health & Ingestion Diagnostic ONLY     │
│  • Status: Disconnected from real-time alert generation queue          │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Core Architecture: The Clean Supervised Trio

### 1.1 The Triad Model Composition
1. **Random Forest Classifier (`random_forest_aml.joblib` | Weight: 0.65)**
   * 150 deep bagging decision trees with balanced subsampling.
   * Dominant precision driver (Precision@100 = 89.0%). Eliminates high-volume false positives by enforcing multi-path consensus across decorrelated splits.
2. **Corrected LightGBM v2 (`lightgbm_aml_v2.joblib` | Weight: 0.30)**
   * 117 gradient boosted decision trees fitted with early stopping on validation PR-AUC.
   * Resolves the Phase 2 early-stopping defect. Provides high-sensitivity coverage (97.36% standalone recall) and powers real-time mathematical **TreeSHAP** feature explanations.
3. **Weighted Logistic Regression (`logistic_baseline.joblib` | Weight: 0.05)**
   * L2-regularized linear model with standard feature scaling.
   * Evaluated via simplex grid search on validation data (+0.015 PR-AUC gain over tree-only blends). Acts as an inductive linear anchor preventing decision tree saturation on out-of-distribution tail spikes.

### 1.2 Governance Notice: Score Semantics
* **TraceX AML Risk Index (0–100):** Displayed on investigator dashboards as an operational suspicion index ($S_{\text{Trio}} \in [0.0, 1.0]$ scaled to 0–100).
* **Regulatory Compliance Notice:** In compliance with Model Risk Management (MRM / SR 11-7) standards, the output is documented as a **priority ranking index**, **NOT** an unadjusted Bayesian posterior probability of criminal guilt.

### 1.3 Two-Tier Validation Operating Thresholds
Thresholds were derived strictly from the chronological validation split (`2022-09-08` to `2022-09-10`, 5,708 records, zero test data exposure):
* **Primary Priority Alert Threshold ($\tau = 0.7779$):** Enforces a strict validation false-positive rate constraint ($\text{FPR}_{\text{val}} \le 0.08\%$). On 209,437 held-out test transactions, it achieves **70.19% recall**, **16.62% precision**, and cuts false positives to **5.02 false alarms per true catch** (down from 14.4 in legacy stacks).
* **Secondary Elevated Surveillance Threshold ($\tau = 0.4059$):** Validation F1-optimal operating point. Raises cumulative test capture to **96.26% sensitivity** (1,056 of 1,097 laundering operations) for passive behavioral watchlists.

### 1.4 Elimination of Hidden Collinear Models & IsoForest Decoupling
* **Zero Double Counting:** XGBoost, CatBoost, Stacking Classifier, Soft Voting, and the Calibrated Ensemble are completely excised from the active live inference forward pass.
* **Isolation Forest Role:** Relegated strictly to an **offline data-integrity diagnostic** (detecting corrupted feeds and pipeline decimal-shift bugs). It is disconnected from real-time alert generation, preventing the catastrophic 1,744:1 false-positive flood documented in the technical audit.

---

## 2. Complete Technology Stack

| Layer | Component | Version / Technology | Key Purpose & Configuration |
| :--- | :--- | :--- | :--- |
| **Frontend** | Framework | **React 18 + TypeScript** | Strongly typed institutional SPA architecture |
| | Build Tool | **Vite 6.4.6** | Sub-second HMR and optimized production bundling |
| | Styling System | **Tailwind CSS 3.4** | Institutional slate/teal design system |
| | State Management | **React Hooks & Custom Stores** | Session synchronization and live data polling |
| | Icons & UI Assets | **Lucide React** | Consistent institutional SVG iconography |
| **Backend** | API Framework | **FastAPI 0.115+** | High-performance asynchronous REST endpoints |
| | Application Server | **Uvicorn** | ASGI web server with auto-reload capability |
| | Data Validation | **Pydantic v2** | Strict request/response typing and payload sanitization |
| | Database Engine | **PostgreSQL 16** | Relational persistence on `localhost:5432` (`tracex_sentinel`) |
| | ORM Layer | **SQLAlchemy 2.0** | Transaction pooling and declarative relational mapping |
| **Machine Learning** | Core Framework | **Scikit-Learn 1.5+** | Random Forest, Logistic Regression, StandardScaler |
| | GBDT Engine | **LightGBM 4.5+** | Corrected 117-tree gradient booster & TreeSHAP |
| | Feature Store | **DuckDB 1.1+ & Polars** | Out-of-core windowed behavioral aggregation over 430M+ rows |
| | Serialization | **Joblib** | Atomic model artifact persistence |
| **Security & Auth** | Identity Verification | **Mandatory 2FA Email OTP** | Cryptographically secure 6-digit challenge on EVERY login |
| | Digest Hashing | **HMAC-SHA256 (Keyed)** | Secure OTP challenge generation & timing-safe verification |
| | Session Protection | **HTTP-Only Secure Cookies** | SameSite=Lax, strict expiration, replay protection |
| | Reauthentication | **Zero-Bypass Policy** | Strict session termination; no trusted device exemptions |

---

## 3. Empirical Verification & Benchmark Summary

All metrics independently verified across all **209,437 held-out chronological test transactions** (`2022-09-10` onward, `1,097` confirmed illicit laundering events):

| Evaluation Metric | Legacy 9-Model Stack | Flawed 4-Model Proposal | **Clean Supervised Trio (Current Release)** | Status / Impact |
| :--- | :---: | :---: | :---: | :--- |
| **PR-AUC (Precision-Recall Area)** | 0.3785 | 0.3694 | **0.3880** | **+0.0095 absolute increase (+2.51% relative over Stacking)** |
| **ROC-AUC** | 0.9822 | 0.9831 | **0.9832** | Exceptional discriminative separation |
| **Precision@100 (Top-100 Triage)** | 94.00% | 85.00% | **89.00%** | 89 of top 100 alerts are confirmed criminals |
| **Precision@500 (Shift Triage)** | 54.40% | 55.80% | **56.00%** | Over half of top 500 alerts are illicit (280/500) |
| **Operational Threshold ($\tau$)** | 0.1259 | 0.1259 | **0.7779 (Surveillance: 0.4059)** | Validation-frozen operating points |
| **Detection Recall at Alert $\tau$** | 95.99% | 96.44% | **70.19% (Surveillance: 96.26%)** | Controlled two-tier sensitivity |
| **Operational Precision at Alert $\tau$** | 6.49% | 6.53% | **16.62%** | **2.5x higher precision than legacy stack** |
| **False-to-True Ratio (FP/TP)** | 14.40 : 1 | 14.30 : 1 | **5.02 : 1** | **65% reduction in compliance alert burden** |
| **Hidden / Redundant Models** | 9 models | 2 hidden (XGB/CB) | **ZERO (100% Transparent)** | Clean governance sign-off |

### 3.1 Scoped Latency and Throughput Benchmarks
To prevent misleading architectural claims, latency and throughput are documented across four distinct, rigorously isolated measurement scopes:

1. **Scope 1 — Pure Model Mathematical Inference (Single Transaction, batch=1, in-memory, zero DB):**
   * Forward passes of Random Forest, LightGBM v2, and Logistic Regression combined:
   * **Median Latency:** `32.80 ms` | **p95 Latency:** `39.40 ms`.
2. **Scope 2 — End-to-End REST API Latency (Single Transaction, HTTP POST /transactions/score):**
   * Includes: FastAPI routing, Pydantic validation, 20-feature windowed behavioral querying in PostgreSQL, 3-model forward pass, LightGBM TreeSHAP attributions, and idempotent alert persistence in PostgreSQL:
   * **Median Latency:** `45.05 ms – 49.48 ms` | **p95 Latency:** `48.16 ms – 55.73 ms` (Fully compliant with < 100 ms SLA).
3. **Scope 3 — In-Memory Micro-Batch Inference (Vectorized NumPy Execution):**
   * Batch size 10: `46.82 ms` total batch execution (**`4.68 ms`** per transaction).
   * Batch size 100: `46.75 ms` total batch execution (**`0.47 ms`** per transaction).
   * Batch size 1,000: `64.34 ms` total batch execution (**`0.064 ms`** per transaction).
4. **Scope 4 — Throughput Profiles:**
   * **In-Memory Batch Throughput (batch=1,000):** **`~15,540 transactions / second`**.
   * **Real-Time REST API Throughput (Single-tx HTTP with synchronous DB commit):** **`~20 – 22 transactions / second / Uvicorn worker`**.

---

## 4. Test Suite Execution & Quality Verification

All integration, security, regression, and model test suites pass at 100%:

```
========================================================================================
Test Suite Execution Results
========================================================================================
1. tests/test_clean_trio_live.py         ->  6 /  6 PASSED  (Trio weights, thresholds, latency)
2. tests/test_scoring_api.py             -> 36 / 36 PASSED  (Scoring CRUD, SHAP, DB persistence)
3. tests/test_multi_model_api.py         -> 24 / 24 PASSED  (Active triad, consensus, schemas)
4. tests/test_transactions.py            -> 27 / 27 PASSED  (Transaction CRUD, input validation)
5. tests/test_phase6_security.py         -> 12 / 12 PASSED  (Mandatory OTP 2FA, session expiry)
6. tests/test_phase5_hardening.py        ->  6 /  6 PASSED  (Idempotency, notes, zero orphans)
7. tests/test_dashboard.py               -> 11 / 11 PASSED  (Dashboard aggregation, KPIs)
8. tests/test_frontend_migration.py      ->  8 /  8 PASSED  (React routes, component contracts)
9. tests/test_model_pipeline.py          ->  6 /  6 PASSED  (Artifact validation, feature schema)
10. tests/test_parquet_pipeline.py       ->  5 /  5 PASSED  (Manifest parity, 430M+ rows verified)
----------------------------------------------------------------------------------------
Total Automated Test Assertions:         141 PASSED | 0 FAILED (100.0% Pass Rate)
========================================================================================
```

---

## 5. Startup & Operational Instructions

### Prerequisites
* Windows 11 / Linux with Python 3.11+
* Node.js 18+ and npm
* PostgreSQL 16 active on `localhost:5432` with database `tracex_sentinel`

### Step 1: Environment Configuration
Copy the template and set environment variables:
```powershell
cp .env.example .env
# Edit .env with your PostgreSQL credentials and strong secret keys
```

### Step 2: Database Initialization (CRITICAL OPERATIONAL RULES)
> [!IMPORTANT]
> **WHEN TO RUN INITIALIZATION / MIGRATIONS:**
> * **First-Time Clean Install ONLY:** Run `python database/init_db.py` to create schema tables on a newly created, empty database.
> * **Schema Upgrades ONLY:** Run migration scripts (e.g. `python database/migrations_phase7.py`) once when upgrading an older schema version.
> * **Routine Application Startup / Demo:** **DO NOT rerun database initialization or migrations.** Existing accounts, audit logs, and operational alerts are already persisted. Rerunning initialization on an active database may reset operational state.

### Step 3: Start the FastAPI Backend
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
* Backend API Documentation: `http://127.0.0.1:8000/docs`
* Health Check: `http://127.0.0.1:8000/health`

### Step 4: Start the React Frontend
In a separate terminal:
```powershell
npm --prefix frontend run dev
```
* Dashboard URL: `http://localhost:5173`

### Step 5: Operator Login & Two-Factor Verification
1. Open `http://localhost:5173` in your browser.
2. Enter your provisioned administrator email and password.
3. **Local Development OTP Delivery Notice:**  
   Because external SMTP transport is optional, local development environments print single-use 6-digit OTP codes directly to the backend terminal:
   ```
   ======================================================================
    [2FA LOCAL DEVELOPMENT DISPATCH — NON-PRODUCTION SIMULATION ONLY]
    Target Administrator: admin@tracex.sentinel
    >>> YOUR 6-DIGIT VERIFICATION CODE IS:  XXXXXX  <<<
    Valid for 5 minutes (single-use). Local terminal dispatch for development.
   ======================================================================
   ```
4. Enter the 6-digit verification code to access the TraceX Sentinel 2.0 dashboard.
5. **Credential Rotation:** Administrator credentials can be rotated at any time via:
   ```powershell
   .\.venv\Scripts\python.exe scripts/rotate_admin_credentials.py
   ```

---

## 6. Documented Limitations & Model Governance Notes

1. **Class Imbalance & Base Rate Shift:**  
   Because training data employed a 20:1 negative downsampling ratio (18.18% base rate) while test data preserves the natural 0.52% illicit rate, raw scores are normalized **suspicion rankings (0–100)**, not direct posterior probabilities of guilt.
2. **Cold-Start Behavioral Aggregation:**  
   New bank accounts without 24-hour or 72-hour transaction histories default velocity aggregations to zero. The system explicitly returns structured limitation notes (`limitations` field) advising analysts of limited historical context.
3. **Periodic Concept Drift Recalibration:**  
   Macroeconomic payment methods and crypto rails evolve. We recommend retraining the Clean Supervised Trio quarterly using a 90-day rolling window to preserve the 0.3880 PR-AUC baseline.

---

## Final Release Verdict: **READY FOR DEMO**

TraceX Sentinel 2.0 with the Clean Supervised Trio is verified, fully tested, leak-free, and operational.
