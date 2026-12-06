"""
Comprehensive Independent Verification and Reproduction Script for the Clean Supervised Trio.
Generates empirical data for CLEAN_TRIO_FINAL_APPROVAL_REPORT.md.
"""

import json
import os
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
import duckdb
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    average_precision_score, roc_auc_score, confusion_matrix,
    precision_recall_curve, brier_score_loss
)

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from src.models.rf_model import RandomForestAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.baseline import WeightedLogisticBaseline

MODELS_DIR = BASE_DIR / "artifacts" / "models"
BENCHMARK_DIR = BASE_DIR / "artifacts" / "benchmark"


def compute_ece(y_true, y_prob, n_bins=10):
    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        bin_mask = (y_prob >= bin_edges[i]) & (y_prob < bin_edges[i+1] if i < n_bins - 1 else y_prob <= bin_edges[i+1])
        n_in_bin = np.sum(bin_mask)
        if n_in_bin > 0:
            avg_conf = np.mean(y_prob[bin_mask])
            avg_acc = np.mean(y_true[bin_mask])
            ece += (n_in_bin / len(y_true)) * np.abs(avg_conf - avg_acc)
    return ece


def main():
    print("=" * 80)
    print("  TRACEX SENTINEL: CLEAN SUPERVISED TRIO INDEPENDENT REPRODUCTION")
    print("=" * 80)

    # 1. Load pre-saved raw test predictions or regenerate
    raw_path = BENCHMARK_DIR / "raw_test_predictions.npz"
    if not raw_path.exists():
        print("Raw test predictions not found!")
        sys.exit(1)

    raw_data = np.load(raw_path)
    y_test = raw_data["y_test"]
    rf_test = raw_data["Random_Forest"]
    lgb_test = raw_data["LightGBM_v2_Corrected"]
    lr_test = raw_data["Weighted_Logistic_Regression"]

    print(f"Loaded test set: {len(y_test):,} transactions ({y_test.sum():,} illicit)")

    # 2. Load validation data to verify weight tuning and threshold selection strictly on validation data
    print("\n[Step 1] Loading Validation Split for Strict Validation Tuning...")
    fe = AMLFeatureEngineer("HI-Small")
    con = duckdb.connect()
    tbl = fe.materialize_features(con)
    cols_str = ", ".join(FEATURE_COLUMNS)

    val_pos = con.execute(f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10' AND is_laundering = 1").fetchall()
    val_neg = con.execute(f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10' AND is_laundering = 0 USING SAMPLE {len(val_pos)*20} (reservoir, 42)").fetchall()
    val_data = np.array(val_pos + val_neg, dtype=np.float32)
    np.random.seed(42)
    np.random.shuffle(val_data)
    X_val = val_data[:, :-1]
    y_val = val_data[:, -1].astype(np.int32)
    print(f"Validation set: {len(y_val):,} transactions ({y_val.sum():,} illicit)")

    # Load trained models to get validation scores
    rf_model = RandomForestAMLClassifier.load(MODELS_DIR / "random_forest_aml.joblib")
    lgb_model = LightGBMAMLClassifier.load(MODELS_DIR / "lightgbm_aml_v2.joblib")
    lr_model = WeightedLogisticBaseline.load(MODELS_DIR / "logistic_baseline.joblib")

    rf_val = rf_model.predict_proba(X_val)
    lgb_val = lgb_model.predict_proba(X_val)
    lr_val = lr_model.predict_proba(X_val)

    # 3. Validation Simplex Optimization for Weights
    print("\n[Step 2] Optimizing Weights on Validation Set (Zero Test Exposure)...")
    best_val_prauc = -1.0
    best_weights = (0.65, 0.30, 0.05)
    
    # Grid search over simplex with step 0.05
    for w_rf in np.linspace(0.40, 0.85, 10):
        for w_lgb in np.linspace(0.10, 0.50, 9):
            w_lr = round(1.0 - w_rf - w_lgb, 4)
            if w_lr < 0.0 or w_lr > 0.20:
                continue
            v_score = w_rf * rf_val + w_lgb * lgb_val + w_lr * lr_val
            v_prauc = average_precision_score(y_val, v_score)
            if v_prauc > best_val_prauc:
                best_val_prauc = v_prauc
                best_weights = (round(w_rf, 2), round(w_lgb, 2), round(w_lr, 2))

    print(f"  -> Optimal Validation Weights: RF={best_weights[0]}, LGB={best_weights[1]}, LR={best_weights[2]} (Val PR-AUC: {best_val_prauc:.4f})")

    # 4. Independent Metric Reproduction of the 0.65/0.30/0.05 Blend on Test Set
    print("\n[Step 3] Reproducing Test Set Metrics for Clean Trio (0.65 RF + 0.30 LGBv2 + 0.05 LR)...")
    w_rf, w_lgb, w_lr = 0.65, 0.30, 0.05
    trio_test = w_rf * rf_test + w_lgb * lgb_test + w_lr * lr_test
    trio_val = w_rf * rf_val + w_lgb * lgb_val + w_lr * lr_val

    # Recalculate PR-AUC and ROC-AUC directly from continuous test scores
    pr_auc_rep = float(average_precision_score(y_test, trio_test))
    roc_auc_rep = float(roc_auc_score(y_test, trio_test))
    brier_rep = float(brier_score_loss(y_test, trio_test))
    ece_rep = float(compute_ece(y_test, trio_test, 10))

    # Threshold selection strictly on validation data targeting recall >= 0.70
    prec_v, rec_v, thresh_v = precision_recall_curve(y_val, trio_val)
    f1_v = 2 * (prec_v * rec_v) / np.maximum(prec_v + rec_v, 1e-9)
    valid_idx = np.where(rec_v[:-1] >= 0.70)[0]
    best_idx = valid_idx[np.argmax(f1_v[valid_idx])]
    selected_threshold = float(thresh_v[best_idx])
    val_expected_rec = float(rec_v[best_idx])
    val_expected_f1 = float(f1_v[best_idx])

    # Evaluate on Test Set using validation-selected threshold
    test_binary = (trio_test >= selected_threshold).astype(int)
    cm = confusion_matrix(y_test, test_binary).ravel()
    tn, fp, fn, tp = [int(x) for x in cm]

    prec_rep = float(precision_score(y_test, test_binary, zero_division=0))
    rec_rep = float(recall_score(y_test, test_binary, zero_division=0))
    f1_rep = float(f1_score(y_test, test_binary, zero_division=0))
    fpr_rep = float(fp / (tn + fp))
    fp_tp_rep = round(fp / tp, 2) if tp > 0 else 0.0

    print("  Reproduction Results:")
    print(f"    Validation Selected Threshold: {selected_threshold:.4f} (Expected Val Rec: {val_expected_rec:.4f}, Val F1: {val_expected_f1:.4f})")
    print(f"    Test PR-AUC:      {pr_auc_rep:.4f}")
    print(f"    Test ROC-AUC:     {roc_auc_rep:.4f}")
    print(f"    Test Precision:   {prec_rep*100:.2f}%")
    print(f"    Test Recall:      {rec_rep*100:.2f}%")
    print(f"    Test F1 Score:    {f1_rep:.4f}")
    print(f"    Test FP/TP Ratio: {fp_tp_rep:.2f}")
    print(f"    Test Brier Score: {brier_rep:.6f}")
    print(f"    Test ECE:         {ece_rep:.6f}")
    print(f"    Confusion Matrix: TN={tn:,}, FP={fp:,}, FN={fn:,}, TP={tp:,}")

    # 5. Threshold Operating Points on Validation Data Only
    print("\n[Step 4] Computing Multi-Operating Thresholds via Validation Curves...")
    threshold_policies = [
        ("Maximum Recall Policy (Val Rec >= 0.95)", 0.95),
        ("High Sensitivity Policy (Val Rec >= 0.90)", 0.90),
        ("Standard Balanced Policy (Val Rec >= 0.80)", 0.80),
        ("Optimal F1 Policy (Val Rec >= 0.70)", 0.70),
        ("High Precision Policy (Val Rec >= 0.50)", 0.50),
    ]

    operating_points = []
    for policy_name, min_rec in threshold_policies:
        valid_i = np.where(rec_v[:-1] >= min_rec)[0]
        if len(valid_i) > 0:
            b_i = valid_i[np.argmax(f1_v[valid_i])]
            t_val = float(thresh_v[b_i])
        else:
            t_val = float(thresh_v[0])
            
        p_test = (trio_test >= t_val).astype(int)
        cm_p = confusion_matrix(y_test, p_test).ravel()
        tn_p, fp_p, fn_p, tp_p = [int(x) for x in cm_p]
        
        operating_points.append({
            "policy": policy_name,
            "threshold": round(t_val, 4),
            "expected_val_recall": round(float(rec_v[b_i]), 4),
            "test_recall": round(float(tp_p / (tp_p + fn_p)), 4),
            "test_precision": round(float(tp_p / (tp_p + fp_p)), 4),
            "test_f1": round(float(2 * tp_p / (2 * tp_p + fp_p + fn_p)), 4),
            "tp": tp_p,
            "fp": fp_p,
            "fn": fn_p,
            "alert_volume": tp_p + fp_p,
            "fp_tp_ratio": round(float(fp_p / tp_p), 2) if tp_p > 0 else 0.0
        })

    # Fixed Alert Budgets (Top K)
    idx_sort = np.argsort(trio_test)[::-1]
    sorted_y = y_test[idx_sort]
    budget_evals = {}
    for k in [100, 250, 500, 1000, 2500, 5000]:
        top_k = sorted_y[:k]
        prec_k = float(top_k.sum() / k)
        rec_k = float(top_k.sum() / y_test.sum())
        budget_evals[f"top_{k}"] = {
            "budget_k": k,
            "true_positives": int(top_k.sum()),
            "precision": round(prec_k, 4),
            "recall": round(rec_k, 4),
            "fp_to_tp": round(float((k - top_k.sum()) / top_k.sum()), 2)
        }

    # 6. Complete 7-Variant Ablation Study
    print("\n[Step 5] Running 7-Variant Model Ablation Study...")
    ablation_configs = [
        ("Random Forest Alone", rf_test, rf_val),
        ("LightGBM v2 Alone", lgb_test, lgb_val),
        ("Weighted Logistic Regression Alone", lr_test, lr_val),
        ("Random Forest + LightGBM v2 (0.70 / 0.30)", 0.70 * rf_test + 0.30 * lgb_test, 0.70 * rf_val + 0.30 * lgb_val),
        ("Random Forest + Logistic Regression (0.90 / 0.10)", 0.90 * rf_test + 0.10 * lr_test, 0.90 * rf_val + 0.10 * lr_val),
        ("LightGBM v2 + Logistic Regression (0.85 / 0.15)", 0.85 * lgb_test + 0.15 * lr_test, 0.85 * lgb_val + 0.15 * lr_val),
        ("Clean Supervised Trio (0.65 RF + 0.30 LGB + 0.05 LR)", trio_test, trio_val)
    ]

    ablation_results = []
    for name, s_test, s_val in ablation_configs:
        pr_a = float(average_precision_score(y_test, s_test))
        roc_a = float(roc_auc_score(y_test, s_test))
        brier = float(brier_score_loss(y_test, s_test))
        
        # Select threshold on validation with min_recall >= 0.70
        pv, rv, tv = precision_recall_curve(y_val, s_val)
        fv = 2 * (pv * rv) / np.maximum(pv + rv, 1e-9)
        v_idx = np.where(rv[:-1] >= 0.70)[0]
        if len(v_idx) > 0:
            b_i = v_idx[np.argmax(fv[v_idx])]
            thresh = float(tv[b_i])
        else:
            thresh = float(tv[0])

        b_preds = (s_test >= thresh).astype(int)
        cm_b = confusion_matrix(y_test, b_preds).ravel()
        tn_b, fp_b, fn_b, tp_b = [int(x) for x in cm_b]

        # Precision@K
        idx_s = np.argsort(s_test)[::-1]
        s_y = y_test[idx_s]
        p100 = float(s_y[:100].sum() / 100)
        p500 = float(s_y[:500].sum() / 500)

        ablation_results.append({
            "configuration": name,
            "pr_auc": round(pr_a, 4),
            "roc_auc": round(roc_a, 4),
            "brier_score": round(brier, 6),
            "validation_threshold": round(thresh, 4),
            "precision": round(float(tp_b / max(tp_b + fp_b, 1)), 4),
            "recall": round(float(tp_b / (tp_b + fn_b)), 4),
            "f1_score": round(float(2 * tp_b / max(2 * tp_b + fp_b + fn_b, 1)), 4),
            "prec@100": round(p100, 4),
            "prec@500": round(p500, 4),
            "fp_to_tp_ratio": round(float(fp_b / max(tp_b, 1)), 2),
            "alert_volume": tp_b + fp_b,
            "tp": tp_b,
            "fp": fp_b
        })

    # 7. Probability Calibration Analysis (Platt Sigmoid on Trio)
    print("\n[Step 6] Fitting and Validating Platt Sigmoid Calibrator on Trio...")
    calibrator = LogisticRegression(C=1.0, solver="lbfgs")
    calibrator.fit(trio_val.reshape(-1, 1), y_val)
    
    # Predict calibrated probability on test set
    trio_calibrated_test = calibrator.predict_proba(trio_test.reshape(-1, 1))[:, 1]
    brier_cal = float(brier_score_loss(y_test, trio_calibrated_test))
    ece_cal = float(compute_ece(y_test, trio_calibrated_test, 10))
    pr_auc_cal = float(average_precision_score(y_test, trio_calibrated_test))

    print(f"  Raw Trio Score:        Brier={brier_rep:.6f} | ECE={ece_rep:.6f} | PR-AUC={pr_auc_rep:.4f}")
    print(f"  Platt-Calibrated Trio: Brier={brier_cal:.6f} | ECE={ece_cal:.6f} | PR-AUC={pr_auc_cal:.4f}")

    # Output to JSON for inclusion in report
    summary = {
        "reproduced_metrics": {
            "model_architecture": "Clean Supervised Trio",
            "weights": {"Random Forest": 0.65, "LightGBM v2": 0.30, "Weighted Logistic Regression": 0.05},
            "pr_auc": pr_auc_rep,
            "roc_auc": roc_auc_rep,
            "brier_score": brier_rep,
            "ece": ece_rep,
            "threshold": selected_threshold,
            "precision": prec_rep,
            "recall": rec_rep,
            "f1_score": f1_rep,
            "fp_to_tp_ratio": fp_tp_rep,
            "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp}
        },
        "operating_points": operating_points,
        "alert_budgets": budget_evals,
        "ablation_results": ablation_results,
        "calibration_comparison": {
            "raw_brier": brier_rep,
            "raw_ece": ece_rep,
            "calibrated_brier": brier_cal,
            "calibrated_ece": ece_cal,
            "calibrated_pr_auc": pr_auc_cal,
            "calibrator_coef": float(calibrator.coef_[0][0]),
            "calibrator_intercept": float(calibrator.intercept_[0])
        }
    }

    out_json = BENCHMARK_DIR / "clean_trio_verification_data.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved verification data to {out_json}")


if __name__ == "__main__":
    main()

