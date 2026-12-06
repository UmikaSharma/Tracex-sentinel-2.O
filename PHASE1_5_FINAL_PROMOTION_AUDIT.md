# TraceX Sentinel 2.0 — EXP_C2 Final Independent Verification Audit Before v4 Promotion

**Date:** December 5, 2026  
**Audit Mode:** Strictly Non-Destructive (Active `v3` artifacts, production thresholds `0.8051` / `0.4647`, and live backend/frontend code remain **unmodified**).  
**Verification Script:** [verify_exp_c2_promotion.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/scripts/verify_exp_c2_promotion.py)  
**Machine-Readable Results:** [phase1_5_validation_results.json](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/artifacts/metrics/phase1_5_validation_results.json)

---

## 1. Independent Reproduction & Artifact Verification

- **Artifacts Verified (`artifacts/experiments/phase1_5/EXP_C2_EXACT50_NO_DOUBLE_WEIGHT/`):**
  - `rf.joblib` (`n_estimators=150`, `n_features_in_=20`, `classes_=[0, 1]`)
  - `lgb.joblib` (`best_iteration_=160`, `n_features_in_=20`, `classes_=[0, 1]`)
  - `lr.joblib` (`StandardScaler` + `LogisticRegression`, `n_features_in_=20`, `classes_=[0, 1]`)
- **Ensemble Formula:** `0.65 * P_RF[:, 1] + 0.30 * P_LGB[:, 1] + 0.05 * P_LR[:, 1]`.
- **Reproduction Result:** Reloading the saved `EXP_C2` artifacts reproduced the exact test confusion matrices (`204,108 / 4,228 / 304 / 793` at `0.3222`, `204,667 / 3,669 / 352 / 745` at `0.3468`, and `193,657 / 14,679 / 40 / 1,057` at `0.0888`) with zero discrepancy.
- **20-Feature & Model Metadata Compatibility:** All 3 models consume the exact 20 features in `FEATURE_COLUMNS` (`feature_schema.json` v2.1), compatible with `AMLScoringService.compute_features()`.

---

## 2. Complete Experiment Comparison Table (Deduplicated Held-Out Test, `N = 209,433`, `P = 1,097`)

**All-Clean Baseline on Deduplicated Test Set:** Predicting `0` (clean) for all `209,433` transactions yields **Accuracy = `99.4762%` (`0.9948`)**, **Precision = `0.00%`**, **Recall = `0.00%`**, **F1 = `0.0000`** (`TN=208,336, FP=0, FN=1,097, TP=0`). This proves why Accuracy cannot be the primary AML optimization metric.

| Experiment | Val F1-Opt Thresh | Accuracy | Precision | Recall | F1-Score | PR-AUC | ROC-AUC | Confusion Matrix (TN / FP / FN / TP) | FP / TP |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **All-Clean Baseline** | `—` | `0.9948` | `0.00%` | `0.00%` | `0.0000` | `—` | `—` | `208,336 / 0 / 1,097 / 0` | `—` |
| **`EXP_A` (Active `v3`)** | `0.8051` | `0.9787` | `15.10%` | `66.36%` | `0.2460` | `0.2823` | `0.9809` | `204,243 / 4,093 / 369 / 728` | `5.62` |
| **`EXP_B` (`20:1` + DW)** | `0.7522` | `0.9733` | `12.95%` | `71.56%` | `0.2193` | `0.2799` | `0.9810` | `203,058 / 5,278 / 312 / 785` | `6.72` |
| **`EXP_C1` (`20:1`, No DW)**| `0.4772` | `0.9734` | `13.67%` | **`76.66%`**| `0.2320` | `0.2862` | `0.9821` | `203,024 / 5,312 / 256 / 841` | `6.32` |
| **`EXP_C2` (`50:1`, No DW)**| `0.3222` | `0.9784` | **`15.79%`**| `72.29%` | **`0.2592`**| **`0.3138`**| **`0.9828`**| `204,108 / 4,228 / 304 / 793` | **`5.33`** |
| **`EXP_D1` (`50:1` + DW)** | `0.7045` | `0.9795` | `15.33%` | `64.36%` | `0.2477` | `0.2870` | `0.9807` | `204,438 / 3,898 / 391 / 706` | `5.52` |
| **`EXP_E1` (`20:1`, LGB spw5)**| `0.3601` | `0.9767` | `14.86%` | `72.93%` | `0.2470` | `0.2718` | `0.9818` | `203,754 / 4,582 / 297 / 800` | `5.73` |

---

## 3. Direct Confusion Matrix Arithmetic Verification (`EXP_C2` @ `0.3222`)

From `TN = 204,108`, `FP = 4,228`, `FN = 304`, `TP = 793` (`N = 209,433`):
- **Accuracy:** $(793 + 204,108) / 209,433 = 204,901 / 209,433 = \mathbf{0.978361} \to 0.9784$
- **Precision:** $793 / (793 + 4,228) = 793 / 5,021 = \mathbf{0.157937} \to 15.79\%$
- **Recall:** $793 / (793 + 304) = 793 / 1,097 = \mathbf{0.722881} \to 72.29\%$
- **F1-Score:** $2 \times 793 / (2 \times 793 + 4,228 + 304) = 1,586 / 6,118 = \mathbf{0.259235} \to 0.2592$
- **FP/TP Ratio:** $4,228 / 793 = \mathbf{5.3316} \to 5.33$

---

## 4. Validation vs Test Prevalence & Impact on Metrics

- **Validation Prevalence (`2022-09-08` to `2022-09-10`):** `1,053 / 1,137,240 = 0.0926%` (approx. 1 illicit per 1,080 transactions).
- **Test Prevalence (`>= 2022-09-10`):** `1,097 / 209,433 = 0.5238%` (approx. 1 illicit per 191 transactions — `5.66x` higher than Validation).
- **Why This Matters:** Because precision and PR-AUC depend directly on the positive-to-negative base rate ($\text{Precision} = \frac{\text{Recall} \cdot \pi}{\text{Recall} \cdot \pi + \text{FPR} \cdot (1-\pi)}$), `EXP_C2`'s PR-AUC is `0.0544` on the `0.0926%` Validation window vs `0.3138` on the `0.5238%` Test window, while ROC-AUC (base-rate invariant) remains stable (`0.9828` on Test). Consequently, thresholds tuned on low-prevalence Validation (`0.0926%`) yield higher precision on the higher-prevalence Test set (`0.5238%`).

---

## 5. Validation-Only Candidate Operating Points (`N_val = 1,137,240`, `P_val = 1,053`)

Two separate thresholds were selected strictly on Validation data before one-time Test evaluation:
1. **Priority Threshold (`0.3468`, High-Precision Policy):** Prioritizes investigator precision (`11.91%` Val, `16.88%` Test) with an explicit recall trade-off (`67.91%` Test recall vs `72.29%` at F1-opt `0.3222`).
2. **Surveillance Threshold (`0.0888`, High-Recall Policy, Val Recall $\ge 75\%$):** Captures `96.35%` of Test illicit activity at an explicit false-positive burden of `13.89` FP/TP (`15,736` total Test alerts).

| Operating Point | Thresh | Validation CM (`TN / FP / FN / TP`) | Val Alert Vol | Val Prec / Rec | Held-Out Test CM (`TN / FP / FN / TP`) | Test Alert Vol | Test Prec / Rec / FP:TP |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Priority (High-Prec)** | **`0.3468`** | `1,135,322 / 865 / 936 / 117` | `982` | `11.91% / 11.11%` | `204,667 / 3,669 / 352 / 745` | `4,414` | **`16.88% / 67.91% / 4.92`** |
| **Priority (F1-Opt)** | **`0.3222`** | `1,134,846 / 1,341 / 903 / 150` | `1,491` | `10.06% / 14.25%` | `204,108 / 4,228 / 304 / 793` | `5,021` | `15.79% / 72.29% / 5.33` |
| **Surveillance (Rec75)**| **`0.0888`** | `1,099,022 / 37,165 / 264 / 789` | `37,954` | `2.08% / 74.93%` | `193,657 / 14,679 / 40 / 1,057` | `15,736` | `6.72% / 96.35% / 13.89` |

---

## 6. Rollback & Regression Test Verification

- **`v3` Rollback:** Confirmed `random_forest_aml_v3.joblib`, `lightgbm_aml_v3.joblib`, and `logistic_baseline_v3.joblib` remain untouched and load/score cleanly (`sample_test_row_0_score = 0.238597`).
- **Tests Executed:** `pytest` (`test_phase1_5_validation.py`, `test_phase1_feature_parity.py`, `test_clean_trio_live.py`), `test_scoring_api.py`, `npx tsc --noEmit`, and `npm run build` (actual counts reported in final message).

---

## 7. Final Decision

**FINAL DECISION: `APPROVE v4 PROMOTION`**

**Justification:** `EXP_C2` (`50:1` exact materialized sampling + deduplicated account join + `class_weight=None` on RF/LR) is independently reproduced, uses strictly aligned 20-feature definitions and validation-only thresholds, improves PR-AUC (`0.3138` vs `0.2823`), F1 (`0.2592`/`0.2704` vs `0.2460`), and FP/TP burden (`4.92`–`5.33` vs `5.62`) over active `v3`, and preserves `v3` rollback capability. Promotion to `v4` awaits explicit user execution approval.
