# TraceX Sentinel 2.0 — V4 Promotion Report (`clean_supervised_trio_v4`)

**Date:** December 5, 2026  
**Release Status:** **`V4 PROMOTION SUCCESSFUL`**  
**Manifest:** [v4_promotion_manifest.json](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/artifacts/metrics/v4_promotion_manifest.json)  
**Rollback Guide:** [V4_ROLLBACK_GUIDE.md](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/V4_ROLLBACK_GUIDE.md)

---

## 1. Promotion Summary
The independently verified `EXP_C2` model configuration (`50:1` exact materialized clean sampling, deduplicated account join, `class_weight=None` on Random Forest and Logistic Regression, `scale_pos_weight=1.0` on LightGBM) has been promoted to **`clean_supervised_trio_v4`**.

---

## 2. Source & Destination Artifact Paths and SHA-256 Hashes

| Component | Source (`EXP_C2`) | Promoted Destination (`v4`) | Size (Bytes) | SHA-256 |
| :--- | :--- | :--- | :---: | :--- |
| **Random Forest** | `artifacts/experiments/phase1_5/EXP_C2_EXACT50_NO_DOUBLE_WEIGHT/rf.joblib` | `artifacts/models/random_forest_aml_v4.joblib` | `20,927,545` | `59bb6e8a16b3118ac0eecb7ffa8344ac31a9f36e746ac4a8bdbd3f06002e1183` |
| **LightGBM** | `artifacts/experiments/phase1_5/EXP_C2_EXACT50_NO_DOUBLE_WEIGHT/lgb.joblib` | `artifacts/models/lightgbm_aml_v4.joblib` | `568,348` | `70680ad8441fb6a44d9cb0a1c8bbc2349a03b0dd516d371967d8916b35cd4d89` |
| **LightGBM Booster** | *(Exported from promoted `lgb.joblib`)* | `artifacts/models/lightgbm_aml_v4.txt` | `558,679` | `0fa57c9c978aa7c2290a56b8013e2eba2a25a1e63f3975f08c3bf81aff684a57` |
| **Logistic Reg.** | `artifacts/experiments/phase1_5/EXP_C2_EXACT50_NO_DOUBLE_WEIGHT/lr.joblib` | `artifacts/models/logistic_baseline_v4.joblib` | `1,781` | `2e4a51a6e5ad387a6f19ff7a8f4b2223130025242269df4e45d8ea4aa8dbc3d1` |

---

## 3. Preserved V3 Backup Paths & SHA-256 Hashes
Copied to `artifacts/models/rollback_v3/` (and retained in `artifacts/models/`):
- `random_forest_aml_v3.joblib`: `f3daf369dc621a13253799685cccc6fe3a2f3740dd29271e9c397c83f44789ba`
- `lightgbm_aml_v3.joblib`: `4edefd86635451d45b576bc11671ac5da0b3624c1377358605c42693a76abb07`
- `lightgbm_aml_v3.txt`: `47b1becad859303786c3e07f18db96cec010317df05bfa8f057ebaa907266395`
- `logistic_baseline_v3.joblib`: `2d9d4180bc9843ec90cffb9deef57168c3b454bbc7f412b743b4bebdc323d3`

---

## 4. Active Backend Configuration & Thresholds
- **Model Version:** `clean_supervised_trio_v4` (`backend/services/aml_scorer.py`)
- **Ensemble Weights:** `0.65` Random Forest + `0.30` LightGBM + `0.05` Logistic Regression
- **Strict Loading:** Raises `FileNotFoundError` if any `v4` artifact is missing (no silent downgrade).
- **Production Thresholds (Selected Exclusively on Validation Data `N=1,137,240`, `P=1,053`):**
  - **Priority High-Precision Threshold ($\tau_{\text{alert}}$):** **`0.3468`** (prioritizes investigator precision with documented recall trade-off)
  - **Surveillance High-Recall Threshold ($\tau_{\text{surv}}$):** **`0.0888`** (captures broad illicit activity; **Operational Disclosure:** generated `37,954` alerts across `1,137,240` validation transactions)
  - **Severity Categorization:** `< 0.0444` `LOW`, `0.0444..0.0887` `MEDIUM`, `0.0888..0.3467` `HIGH`, `>= 0.3468` `CRITICAL`
  - **Risk Score Semantics:** Uncalibrated priority risk-ranking index (`0–100`), not a calibrated fraud probability.

---

## 5. Held-Out Test Metrics (`N = 209,433`, `P = 1,097`, Natural Prevalence `0.5238%`)

| Operating Point | Threshold | Accuracy | Precision | Recall | F1-Score | PR-AUC | ROC-AUC | FP / TP | Test Alerts |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Active Priority (High-Precision)** | **`0.3468`** | `98.08%` | **`16.88%`** | `67.91%` | `0.2704` | `0.3138` | `0.9828` | **`4.92`** | `4,414` |
| **Active Surveillance (High-Recall)** | **`0.0888`** | `92.97%` | `6.72%` | **`96.35%`** | `0.1256` | `0.3138` | `0.9828` | `13.89` | `15,736` |
| **F1-Optimal Eval Reference** | `0.3222` | **`97.84%`** | `15.79%` | `72.29%` | `0.2592` | `0.3138` | `0.9828` | `5.33` | `5,021` |

*(F1-Optimal Confusion Matrix: `TN=204,108, FP=4,228, FN=304, TP=793`.)*

---

## 6. Frontend Synchronization
- Centralized metadata in `frontend/src/lib/utils.ts` (`CLEAN_TRIO_METADATA` & `deriveRiskCategory()`).
- Updated `frontend/src/pages/DiagnosticsPage.tsx` and `frontend/src/pages/MonitoringPage.tsx` to display `clean_supervised_trio_v4`, `v4` weights/thresholds/test metrics, uncalibrated index disclosure, and historical `v1/v2/v3` models marked `INACTIVE`.
- Metadata is static centralized configuration (matching existing backend architecture, which has `/health` and `/health/database` without a separate diagnostics metadata endpoint).

---

## 7. Known Limitations & Deferred Scope
- Trained/evaluated on `HI-Small` only (`HI-Medium`/`HI-Large` Parquet-only).
- Surveillance threshold `0.0888` generates high alert volume (`37,954` on `1.137M` validation rows; `15,736` on `209k` test rows).
- `.env` remains excluded from Git (`.gitignore`).
- Phase 2 (OTP email) and Phase 3 (RBAC/security) remain deferred.
