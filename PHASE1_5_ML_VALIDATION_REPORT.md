# TraceX Sentinel 2.0 — Phase 1.5: ML Validation, Class Imbalance & Performance Improvement Report

**Date:** December 5, 2026  
**Scope:** Non-destructive validation of active `v3` Clean Supervised Trio, DuckDB sampling & join audit, controlled class-imbalance experiments, threshold analysis, and promotion recommendation.  
**Machine-Readable Results:** [phase1_5_validation_results.json](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/artifacts/metrics/phase1_5_validation_results.json)  
**Experiment Script:** [run_phase1_5_validation.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/scripts/run_phase1_5_validation.py)

---

## 1. Current `v3` Baseline

The active production pipeline (`backend/services/aml_scorer.py`, `model_version="clean_supervised_trio_v3"`) loads:
- `artifacts/models/random_forest_aml_v3.joblib` (`150` trees, `class_weight="balanced_subsample"`, weight **`0.65`**)
- `artifacts/models/lightgbm_aml_v3.joblib` (`175` trees, `scale_pos_weight=1.0`, weight **`0.30`**)
- `artifacts/models/logistic_baseline_v3.joblib` (`StandardScaler` + `LogisticRegression(class_weight="balanced")`, weight **`0.05`**)
- Active validation-frozen thresholds: Priority **`0.8051`**, Surveillance **`0.4647`**.
- **Important Governance Note:** Composite scores are uncalibrated risk-ranking indices (`Brier = 0.046565` in `v3`), **not** calibrated fraud probabilities.

---

## 2. Dataset Partition Statistics (`HI-Small`)

Verified directly against `data/processed/HI-Small/transactions.parquet` (`0` nulls across core columns) and `accounts.parquet`:

| Partition | Chronological Boundary | Raw Rows (Deduplicated) | Illicit ($y=1$) | Clean ($y=0$) | Natural Prevalence |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Train (Raw)** | `t < 2022-09-08` | `3,731,672` | `3,027` | `3,728,645` | `0.0811%` |
| **Validation** | `2022-09-08 <= t < 2022-09-10` | `1,137,240` | `1,053` | `1,136,187` | `0.0926%` |
| **Test (Held-Out)**| `t >= 2022-09-10` | `209,433` | `1,097` | `208,336` | `0.5238%` |
| **Total** | Full `HI-Small` | **`5,078,345`** | **`5,177`** | **`5,073,168`** | **`0.1019%`** |

---

## 3. Sampling & Duplicate-Join Root Cause Investigation

1. **Why `v3` Train Had `47,277` Rows Instead of `63,567` (`20:1`):**
   - In `retrain_clean_trio_v3.py`, `SELECT ... FROM feat_tbl WHERE timestamp < '2022-09-08' AND is_laundering = 0 USING SAMPLE 60540 (reservoir, 42)` returned **`44,250`** clean rows instead of `60,540` (~`14.6:1`).
   - **Verified Root Cause:** DuckDB applies `USING SAMPLE N (reservoir)` **prior to / concurrently with** the `WHERE` predicate on the table scan. Because `73.42%` of `HI-Small` is clean `< 2022-09-08`, only `~73.1%` of the `60,540` reservoir survived the `WHERE` filter (`44,250`–`44,509` rows).
   - **Fix Verified:** Materializing the filtered clean training pool into a temp table first (`CREATE TEMP TABLE train_clean_exact ...`) and then running `USING SAMPLE 60540` returns **exact `60,540` rows**.
2. **Duplicate Rows from `accounts.parquet` Join:**
   - `accounts.parquet` has `518,581` rows vs `518,573` distinct `Account Number`s (`8` duplicate account entries).
   - `src/features/engineer.py` joined `parsed_accounts` without `GROUP BY "Account Number"`, inflating Val (`1,137,240 -> 1,137,251`, `+11`) and Test (`209,433 -> 209,437`, `+4`). Deduplicating `parsed_accounts` eliminates all join duplicates.

---

## 4. Class Imbalance Investigation

Active `v3` applies **double imbalance correction**:
1. Training data is already enriched `~79x` (`0.0811% -> 6.40%` illicit via `14.6:1` downsampling).
2. `RandomForestAMLClassifier` (`class_weight="balanced_subsample"`) and `WeightedLogisticBaseline` (`class_weight="balanced"`) then re-weight errors by an additional `~14.6x` on top of the downsampled pool.
3. **Resulting Distortion:** Scores are pushed upward (`p99 = 0.8725`, `Brier = 0.046565`), degrading RF test PR-AUC (`0.2219` with double weighting vs `0.2717` without double weighting at `20:1`, and `0.3086` at `50:1`).
4. **Why Accuracy Is Misleading:** On `209,433` test rows (`0.5238%` illicit), an all-clean baseline predicting `0` for every transaction achieves **`99.48%` accuracy** while achieving **`0.00%` recall** (missing all `1,097` illicit transfers).

---

## 5. Controlled Experiment Configurations (All Ensemble Weights Fixed at `0.65 / 0.30 / 0.05`)

- **EXP_A (Active `v3` Baseline):** `14.6:1` (`47,277` rows) + RF/LR balanced weights, evaluated on deduplicated `209,433` Test.
- **EXP_B:** Exact `20:1` (`63,567` rows) + deduplicated join + RF/LR balanced weights.
- **EXP_C1:** Exact `20:1` (`63,567` rows) + **NO double weighting** (`RF=None, LR=None, LGB spw=1.0`).
- **EXP_C2:** Exact `50:1` (`154,377` rows) + **NO double weighting** (`RF=None, LR=None, LGB spw=1.0`).
- **EXP_D1:** Exact `50:1` (`154,377` rows) + RF/LR balanced weights.
- **EXP_E1:** Exact `20:1` (`63,567` rows) + `RF=None, LR=None` + regularized LightGBM (`scale_pos_weight=5.0, min_child_samples=50, reg_alpha=1.0, reg_lambda=1.0`).

---

## 6. Held-Out Test Results Comparison (`N = 209,433`, `P = 1,097`, Natural Prevalence `0.5238%`)

All thresholds below were selected **exclusively on natural-prevalence Validation (`1,137,240` rows)** before touching Test:

| Experiment | Val PR-AUC | Test PR-AUC | Test ROC-AUC | Val F1-Opt Thresh | Accuracy | Precision | Recall | F1 | Alert Vol | FP / TP | P@100 | P@500 | Brier |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EXP_A (Active `v3`)** | `0.0413` | `0.2823` | `0.9809` | `0.8051` | `0.9787` | `15.10%` | `66.36%` | `0.2460` | `4,821` | `5.62` | `70.0%` | `45.8%` | `0.0466` |
| **EXP_B (`20:1` + DW)** | `0.0480` | `0.2799` | `0.9810` | `0.7522` | `0.9733` | `12.95%` | `71.56%` | `0.2193` | `6,063` | `6.72` | `66.0%` | `45.6%` | `0.0417` |
| **EXP_C1 (`20:1`, No DW)**| `0.0467` | `0.2862` | `0.9821` | `0.4772` | `0.9734` | `13.67%` | **`76.66%`** | `0.2320` | `6,153` | `6.32` | `67.0%` | `45.4%` | `0.0161` |
| **EXP_C2 (`50:1`, No DW)**| **`0.0544`** | **`0.3138`** | **`0.9828`** | `0.3222` | `0.9784` | **`15.79%`** | `72.29%` | **`0.2592`** | `5,021` | **`5.33`** | `72.0%` | **`46.4%`** | **`0.0080`** |
| **EXP_D1 (`50:1` + DW)** | `0.0440` | `0.2870` | `0.9807` | `0.7045` | `0.9795` | `15.33%` | `64.36%` | `0.2477` | `4,604` | `5.52` | **`74.0%`** | `44.4%` | `0.0329` |
| **EXP_E1 (`20:1`, LGB spw5)**| `0.0400` | `0.2718` | `0.9818` | `0.3601` | `0.9767` | `14.86%` | `72.93%` | `0.2470` | `5,382` | `5.73` | `68.0%` | `42.2%` | `0.0103` |

*(Note: `EXP_E1` caused LightGBM early-stopping to halt at `1` tree due to `scale_pos_weight=5.0` distorting validation average precision.)*

---

## 7. Precision-Recall & Threshold Trade-Off Analysis (`EXP_C2` vs `EXP_A`)

| Operating Policy | Configuration | Threshold | Precision | Recall | F1 | Alert Volume (TN / FP / FN / TP) | FP / TP |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Priority (F1-Opt)** | `EXP_A` (`v3` Active) | `0.8051` | `15.10%` | `66.36%` | `0.2460` | `4,821` (`204,243 / 4,093 / 369 / 728`) | `5.62` |
| **Priority (F1-Opt)** | **`EXP_C2` (`50:1`, No DW)**| `0.3222` | **`15.79%`** | **`72.29%`** | **`0.2592`** | `5,021` (`204,108 / 4,228 / 304 / 793`) | **`5.33`** |
| **High-Precision** | **`EXP_C2` (`50:1`, No DW)**| `0.3468` | **`16.88%`** | `67.91%` | **`0.2704`** | `4,414` (`204,667 / 3,669 / 352 / 745`) | **`4.92`** |
| **High-Recall Surv.**| `EXP_A` (`v3` Active) | `0.4647` | `7.99%` | `95.35%` | `0.1474` | `13,096` (`196,286 / 12,050 / 51 / 1,046`) | `11.52` |
| **High-Recall Surv.**| **`EXP_C2` (`50:1`, No DW)**| `0.0888` | `6.72%` | **`96.35%`** | `0.1256` | `15,736` (`193,657 / 14,679 / 40 / 1,057`) | `13.89` |

---

## 8. Feature & Leakage Audit Summary

- All 20 features in `FEATURE_COLUMNS` match between `src/features/engineer.py` and `backend/services/aml_scorer.py` (`day_of_week` ISO `0=Mon..6=Sun`, `receiver_vol_sum_24h` `SUM(amount_paid)`).
- Strict past-only windows (`INTERVAL 1 SECOND PRECEDING` / `Transaction.timestamp < t_now`) verified with zero future leakage.
- Account-join duplication (`+11` Val, `+4` Test) identified and resolved in `build_deduplicated_feature_table()`.

---

## 9. Runtime, Latency & Artifact Size Comparison

| Experiment | Total Train Time | Single-Tx Median Latency | Single-Tx p95 Latency | Total Artifact Size |
| :--- | :---: | :---: | :---: | :---: |
| **`EXP_A` (`v3` Active)** | — | `29.61 ms` | `44.42 ms` | `~15 MB` |
| **`EXP_B` (`20:1` + DW)** | `21.69 s` | `30.14 ms` | `33.96 ms` | `15.58 MB` |
| **`EXP_C1` (`20:1`, No DW)** | `20.43 s` | `29.34 ms` | `32.14 ms` | `17.41 MB` |
| **`EXP_C2` (`50:1`, No DW)** | `22.41 s` | `29.95 ms` | `34.87 ms` | `20.50 MB` |
| **`EXP_D1` (`50:1` + DW)** | `23.48 s` | `30.16 ms` | `33.27 ms` | `17.67 MB` |
| **`EXP_E1` (`20:1`, LGB spw5)**| `7.02 s` *(1 tree)* | `30.05 ms` | `42.48 ms` | `16.87 MB` |

---

## 10. Promotion Recommendation & Next Steps

1. **Recommendation:** **`EXP_C2` (`50:1` exact materialized sampling + deduplicated account join + NO double class weighting)** demonstrates a genuine, validation-supported improvement over active `v3`:
   - Validation PR-AUC improves from `0.0413` to **`0.0544`** (`+31.7%` relative).
   - Held-out Test PR-AUC improves from `0.2823` to **`0.3138`** (`+0.0315`).
   - Priority Precision (`15.79%` vs `15.10%`), Recall (`72.29%` vs `66.36%`), F1 (`0.2592` vs `0.2460`), and FP/TP burden (`5.33` vs `5.62`) **all improve simultaneously**, while latency remains unchanged (`29.95 ms`).
2. **Current Safety Status:** Active `v3` artifacts, production thresholds (`0.8051` / `0.4647`), and live backend/frontend code remain **untouched** pending explicit user sign-off to promote `EXP_C2` as `v4`.
3. **Recommended Next Step:** Upon user approval, promote `EXP_C2` into `v4` (`clean_supervised_trio_v4` with thresholds `0.3222` / `0.0888`, or high-precision `0.3468`) and permanently apply the deduplicated `parsed_accounts` + materialized `USING SAMPLE` fix to `src/features/engineer.py`.
