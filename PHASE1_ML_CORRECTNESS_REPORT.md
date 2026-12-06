# TraceX Sentinel 2.0 — Phase 1: ML Correctness & Feature Parity Report

**Date:** December 5, 2026  
**Scope:** Training-serving feature parity, Clean Supervised Trio `v3` retraining, natural-prevalence validation threshold selection, backend integration, and regression testing.

---

## 1. Feature Mismatches Identified & Fixed

1. **`day_of_week` Convention Skew:**
   - *Before:* `src/features/engineer.py` used DuckDB `EXTRACT(dow FROM timestamp)` (`0 = Sunday .. 6 = Saturday`), while `backend/services/aml_scorer.py` used Python `datetime.weekday()` (`0 = Monday .. 6 = Sunday`).
   - *Fix:* Standardized `src/features/engineer.py` to `(EXTRACT(isodow FROM timestamp) - 1) as day_of_week` (`0 = Monday .. 6 = Sunday`), matching Python `datetime.weekday()`.
2. **`receiver_vol_sum_24h` Semantic Skew:**
   - *Before:* `src/features/engineer.py` summed `amount_received` (destination currency units), while `backend/services/aml_scorer.py` summed `Transaction.amount` (`Amount Paid`, because PostgreSQL `transactions` has no `amount_received` column).
   - *Fix:* Standardized `src/features/engineer.py` to `SUM(amount_paid)` over the backward 24-hour window, matching PostgreSQL `SUM(Transaction.amount)`.
3. **Schema Metadata (`artifacts/features/feature_schema.json`):**
   - Updated to `schema_version: "2.1"` documenting both conventions while preserving exact 20-feature names and ordering.

---

## 2. Retraining & Natural-Prevalence Validation (`v3`)

- **Script:** `scripts/retrain_clean_trio_v3.py`
- **Splits (`HI-Small`):**
  - Train (`< 2022-09-08`): `47,277` rows (`3,027` illicit, `44,250` clean, `6.40%` positive rate)
  - Validation (`2022-09-08 <= t < 2022-09-10`): `1,137,251` rows (`1,053` illicit, `1,136,198` clean, `0.0926%` **natural prevalence**)
  - Held-Out Test (`>= 2022-09-10`): `209,437` rows (`1,097` illicit, `208,340` clean, `0.5238%` **natural prevalence**)
- **Validation-Only Threshold Selection:**
  - Weights `0.65 RF + 0.30 LGBv3 + 0.05 LRv3` retained (validation simplex search gain `0.0455` vs `0.0413` was `< 0.005`, insufficient to justify changing weights).
  - Priority Alert Threshold (Validation F1-optimal): **`0.8051`**
  - Surveillance Threshold (Validation Recall $\ge 75\%$): **`0.4647`**

---

## 3. Before (`v2`) vs After (`v3`) Held-Out Test Metrics (`N = 209,437`, `P = 1,097`)

| Metric | Previous `v2` Baseline (`τ = 0.7779`) | Corrected `v3` (`τ = 0.8051`) | Corrected `v3` (`τ = 0.4647` Surv.) |
| :--- | :---: | :---: | :---: |
| **PR-AUC** | `0.3880` | **`0.2823`** | `0.2823` |
| **ROC-AUC** | `0.9832` | **`0.9809`** | `0.9809` |
| **Accuracy** | `0.9800` | **`0.9787`** | `0.9422` |
| **Precision** | `16.62%` | **`15.10%`** | `7.99%` |
| **Recall** | `70.19%` | **`66.36%`** | `95.35%` |
| **F1-Score** | `0.2688` | **`0.2460`** | `0.1474` |
| **FP / TP Ratio** | `5.02` | **`5.62`** | `11.52` |
| **Precision@100** | `89.00%` | **`70.00%`** | `70.00%` |
| **Precision@500** | `56.00%` | **`45.80%`** | `45.80%` |
| **Confusion Matrix (TN/FP/FN/TP)** | `204,477 / 3,863 / 327 / 770` | **`204,247 / 4,093 / 369 / 728`** | `196,290 / 12,050 / 51 / 1,046` |
| **Single-Tx Latency (Median / p95)** | — | **`29.09 ms / 31.87 ms`** | — |

**Why `v3` PR-AUC differs from `v2`:** Removing `amount_received` from `receiver_vol_sum_24h` (aligning with PostgreSQL `Transaction.amount`) and removing the `dow` skew eliminated cross-currency magnitude signals that only existed in offline Parquet, and `v3` used 100% natural-prevalence validation (`1.137M` rows, `0.0926%` positive rate) for LightGBM early stopping (`175` trees) and threshold selection instead of a `20:1` downsampled validation set.

---

## 4. Artifacts & Rollback

- **Active `v3` Artifacts (`clean_supervised_trio_v3`):**
  - `artifacts/models/random_forest_aml_v3.joblib`
  - `artifacts/models/lightgbm_aml_v3.joblib` (+ `lightgbm_aml_v3.txt`)
  - `artifacts/models/logistic_baseline_v3.joblib`
- **Preserved `v2` Artifacts (Rollback):**
  - `artifacts/models/random_forest_aml.joblib`, `lightgbm_aml_v2.joblib`, `logistic_baseline.joblib` remain untouched.
  - To roll back without code edits, temporarily move/rename the `*_v3.joblib` files and set `AML_ALERT_THRESHOLD=0.7779` and `AML_SURVEILLANCE_THRESHOLD=0.4059` (or revert `backend/services/aml_scorer.py`).

---

## 5. Remaining Limitations

- Only `HI-Small` was used for training/validation/testing; `HI-Medium`/`HI-Large` remain benchmarked only at Parquet conversion level.
- `from_bank`/`to_bank` default to `"001"` in `TransactionScoreRequest` when omitted, which sets `is_cross_bank = 0.0`.
- `Transaction` table in PostgreSQL stores only `amount` (paid), not `amount_received`.
- Phase 2 (production OTP email) and Phase 3 (RBAC/security hardening) were intentionally deferred.
