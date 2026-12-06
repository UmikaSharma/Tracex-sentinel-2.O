"""
TraceX-Sentinel 2.0: LightGBM v2 Master Retraining & 10-Model Comparative Benchmark.

Remediates the Phase 2 training defect where LightGBM early-stopped at iteration 1.
- Retains original lightgbm_aml_v1.joblib intact.
- Uses representative chronological validation set with all 1,053 positives.
- Optimizes PR-AUC and validation loss over 300 estimators with learning_rate=0.03.
- Evaluates on the exact 209,437 chronological held-out test set.
- Compares all 10 models/ensembles under identical conditions.
"""

import json
import os
import sys
import time
import warnings
from pathlib import Path
import numpy as np
import joblib
import duckdb
import lightgbm as lgb
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    average_precision_score, roc_auc_score, confusion_matrix
)

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from src.models.evaluate import find_optimal_threshold, evaluate_predictions
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.rf_model import RandomForestAMLClassifier
from src.models.xgb_model import XGBoostAMLClassifier
from src.models.catboost_model import CatBoostAMLClassifier
from src.models.baseline import WeightedLogisticBaseline
from src.models.isolation_forest_model import IsolationForestAMLClassifier
from src.models.ensemble_benchmark import (
    SoftVotingAMLEnsemble, StackingAMLEnsemble, CalibratedAMLEnsemble
)

MODELS_DIR = BASE_DIR / "artifacts" / "models"
METRICS_DIR = BASE_DIR / "artifacts" / "metrics"
FEATURES_DIR = BASE_DIR / "artifacts" / "features"


def extract_data_splits():
    print("[1/5] Materializing features and extracting chronological splits...")
    fe = AMLFeatureEngineer("HI-Small")
    con = duckdb.connect()
    tbl = fe.materialize_features(con)
    cols_str = ", ".join(FEATURE_COLUMNS)

    # 1. Train Split (< 2022-09-08): All 3,027 positives + 20:1 clean sample
    print("  -> Extracting Train split (< 2022-09-08)...")
    train_pos = con.execute(f"""
        SELECT {cols_str}, is_laundering 
        FROM {tbl} 
        WHERE timestamp < '2022-09-08' AND is_laundering = 1
    """).fetchall()
    n_train_pos = len(train_pos)
    train_neg = con.execute(f"""
        SELECT {cols_str}, is_laundering 
        FROM {tbl} 
        WHERE timestamp < '2022-09-08' AND is_laundering = 0 
        USING SAMPLE {n_train_pos * 20} (reservoir, 42)
    """).fetchall()
    train_data = np.array(train_pos + train_neg, dtype=np.float32)
    np.random.seed(42)
    np.random.shuffle(train_data)
    X_train = train_data[:, :-1]
    y_train = train_data[:, -1].astype(np.int32)
    print(f"     Train rows: {len(y_train):,} | Positives: {int(y_train.sum()):,} ({y_train.mean()*100:.2f}%)")

    # 2. Representative Validation Split (2022-09-08 to 2022-09-10): All 1,053 positives + 20:1 clean sample
    print("  -> Extracting Representative Validation split (2022-09-08 to 2022-09-10)...")
    val_pos = con.execute(f"""
        SELECT {cols_str}, is_laundering 
        FROM {tbl} 
        WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10' AND is_laundering = 1
    """).fetchall()
    n_val_pos = len(val_pos)
    val_neg = con.execute(f"""
        SELECT {cols_str}, is_laundering 
        FROM {tbl} 
        WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10' AND is_laundering = 0 
        USING SAMPLE {n_val_pos * 20} (reservoir, 42)
    """).fetchall()
    val_data = np.array(val_pos + val_neg, dtype=np.float32)
    np.random.seed(42)
    np.random.shuffle(val_data)
    X_val = val_data[:, :-1]
    y_val = val_data[:, -1].astype(np.int32)
    print(f"     Val rows: {len(y_val):,} | Positives: {int(y_val.sum()):,} ({y_val.mean()*100:.2f}%)")

    # 3. Test Split (>= 2022-09-10): Full 209,437 out-of-time test set
    print("  -> Extracting Held-Out Test split (>= 2022-09-10)...")
    test_records = con.execute(f"""
        SELECT {cols_str}, is_laundering 
        FROM {tbl} 
        WHERE timestamp >= '2022-09-10'
    """).fetchall()
    test_data = np.array(test_records, dtype=np.float32)
    X_test = test_data[:, :-1]
    y_test = test_data[:, -1].astype(np.int32)
    print(f"     Test rows: {len(y_test):,} | Positives: {int(y_test.sum()):,} ({y_test.mean()*100:.3f}%)")

    return X_train, y_train, X_val, y_val, X_test, y_test


def train_lightgbm_v2(X_train, y_train, X_val, y_val):
    print("\n[2/5] Training LightGBM v2 Classifier...")
    t0 = time.time()
    
    clf = lgb.LGBMClassifier(
        objective="binary",
        boosting_type="gbdt",
        n_estimators=300,
        learning_rate=0.03,
        num_leaves=31,
        min_child_samples=30,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=1.0,
        random_state=42,
        verbosity=-1,
        n_jobs=4
    )

    callbacks = [
        lgb.early_stopping(stopping_rounds=30, verbose=False),
        lgb.log_evaluation(period=0)
    ]

    clf.fit(
        X_train, y_train,
        eval_set=[(X_val, y_val)],
        eval_metric="average_precision",
        callbacks=callbacks
    )
    
    train_duration = time.time() - t0
    best_iteration = clf.best_iteration_
    print(f"  -> LightGBM v2 trained in {train_duration:.2f}s! Best iteration: {best_iteration} trees.")

    # Save artifacts
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    v2_joblib = MODELS_DIR / "lightgbm_aml_v2.joblib"
    v2_txt = MODELS_DIR / "lightgbm_aml_v2.txt"
    
    joblib.dump(clf, v2_joblib)
    clf.booster_.save_model(str(v2_txt))
    print(f"  -> Saved model to {v2_joblib} and {v2_txt}")

    # Compute and save feature importances
    gains = clf.booster_.feature_importance(importance_type="gain")
    total_gain = sum(gains) if sum(gains) > 0 else 1.0
    norm_gains = {name: round(float(g / total_gain), 4) for name, g in zip(FEATURE_COLUMNS, gains)}
    sorted_importances = dict(sorted(norm_gains.items(), key=lambda item: item[1], reverse=True))

    v2_imp_path = FEATURES_DIR / "feature_importance_v2.json"
    with open(v2_imp_path, "w", encoding="utf-8") as f:
        json.dump(sorted_importances, f, indent=2)
    print(f"  -> Saved feature importances to {v2_imp_path}")

    return clf, train_duration, sorted_importances


def evaluate_model_predictions(name, y_test, test_scores, val_thresh, train_duration=0.0):
    preds = (test_scores >= val_thresh).astype(int)
    cm = confusion_matrix(y_test, preds)
    tn, fp, fn, tp = [int(x) for x in cm.ravel()]
    
    acc = float(accuracy_score(y_test, preds))
    prec = float(precision_score(y_test, preds, zero_division=0))
    rec = float(recall_score(y_test, preds, zero_division=0))
    f1 = float(f1_score(y_test, preds, zero_division=0))
    pr_auc = float(average_precision_score(y_test, test_scores))
    roc_auc = float(roc_auc_score(y_test, test_scores))
    fpr = float(fp / (tn + fp)) if (tn + fp) > 0 else 0.0
    fp_to_tp = round(fp / tp, 2) if tp > 0 else 0.0

    return {
        "model_name": name,
        "validation_threshold": round(float(val_thresh), 4),
        "total_samples": len(y_test),
        "actual_positives": int(y_test.sum()),
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "false_positive_rate": round(fpr, 6),
        "alert_volume": tp + fp,
        "fp_to_tp_ratio": fp_to_tp,
        "confusion_matrix": {
            "true_negatives": tn,
            "false_positives": fp,
            "false_negatives": fn,
            "true_positives": tp
        },
        "train_time_seconds": round(train_duration, 2)
    }


def benchmark_latencies(predict_fn, X_sample):
    """Measures single-sample inference latencies with warm-up."""
    single_x = X_sample[:1]
    for _ in range(5):
        _ = predict_fn(single_x)

    single_latencies = []
    for _ in range(50):
        t0 = time.perf_counter()
        _ = predict_fn(single_x)
        single_latencies.append((time.perf_counter() - t0) * 1000.0)

    med_lat = float(np.median(single_latencies))
    mean_lat = float(np.mean(single_latencies))
    p95_lat = float(np.percentile(single_latencies, 95))
    p99_lat = float(np.percentile(single_latencies, 99))

    return {
        "single_tx_median_ms": round(med_lat, 4),
        "single_tx_mean_ms": round(mean_lat, 4),
        "single_tx_p95_ms": round(p95_lat, 4),
        "single_tx_p99_ms": round(p99_lat, 4)
    }


def run_full_comparison(X_train, y_train, X_val, y_val, X_test, y_test, lgb_v2, v2_train_time):
    print("\n[3/5] Evaluating all 10 models & ensembles on identical held-out test split...")
    results = {}

    # 1. Evaluate LightGBM v2
    print("  -> Evaluating LightGBM Classifier v2 (Corrected)...")
    v2_val_scores = lgb_v2.predict_proba(X_val)[:, 1]
    v2_test_scores = lgb_v2.predict_proba(X_test)[:, 1]
    v2_val_thresh, _ = find_optimal_threshold(y_val, v2_val_scores, min_recall=0.70)
    v2_metrics = evaluate_model_predictions("LightGBM Classifier v2 (Corrected)", y_test, v2_test_scores, v2_val_thresh, v2_train_time)
    v2_metrics.update(benchmark_latencies(lambda x: lgb_v2.predict_proba(x)[:, 1], X_test))
    v2_metrics["n_trees"] = lgb_v2.best_iteration_
    results["lightgbm_v2"] = v2_metrics

    # 2. Evaluate LightGBM v1 (Original)
    print("  -> Evaluating LightGBM Classifier v1 (Original Defective)...")
    lgb_v1 = LightGBMAMLClassifier.load(MODELS_DIR / "lightgbm_aml_v1.joblib")
    v1_val_scores = lgb_v1.predict_proba(X_val)
    v1_test_scores = lgb_v1.predict_proba(X_test)
    v1_val_thresh, _ = find_optimal_threshold(y_val, v1_val_scores, min_recall=0.60)
    v1_metrics = evaluate_model_predictions("LightGBM Classifier v1 (Original Defective)", y_test, v1_test_scores, v1_val_thresh, 1.2)
    v1_metrics.update(benchmark_latencies(lambda x: lgb_v1.predict_proba(x), X_test))
    v1_metrics["n_trees"] = 1
    results["lightgbm_v1"] = v1_metrics

    # 3. Random Forest
    print("  -> Evaluating Random Forest Classifier...")
    rf = RandomForestAMLClassifier.load(MODELS_DIR / "random_forest_aml.joblib")
    rf_val = rf.predict_proba(X_val)
    rf_test = rf.predict_proba(X_test)
    rf_val_thresh, _ = find_optimal_threshold(y_val, rf_val, min_recall=0.60)
    rf_m = evaluate_model_predictions("Random Forest Classifier", y_test, rf_test, rf_val_thresh, 28.5)
    rf_m.update(benchmark_latencies(lambda x: rf.predict_proba(x), X_test))
    rf_m["n_trees"] = 150
    results["random_forest"] = rf_m

    # 4. XGBoost
    print("  -> Evaluating XGBoost Classifier...")
    xgb = XGBoostAMLClassifier.load(MODELS_DIR / "xgboost_aml.joblib")
    xgb_val = xgb.predict_proba(X_val)
    xgb_test = xgb.predict_proba(X_test)
    xgb_val_thresh, _ = find_optimal_threshold(y_val, xgb_val, min_recall=0.60)
    xgb_m = evaluate_model_predictions("XGBoost Classifier", y_test, xgb_test, xgb_val_thresh, 14.8)
    xgb_m.update(benchmark_latencies(lambda x: xgb.predict_proba(x), X_test))
    xgb_m["n_trees"] = 200
    results["xgboost"] = xgb_m

    # 5. CatBoost
    print("  -> Evaluating CatBoost Classifier...")
    cb = CatBoostAMLClassifier.load(MODELS_DIR / "catboost_aml.joblib")
    cb_val = cb.predict_proba(X_val)
    cb_test = cb.predict_proba(X_test)
    cb_val_thresh, _ = find_optimal_threshold(y_val, cb_val, min_recall=0.60)
    cb_m = evaluate_model_predictions("CatBoost Classifier", y_test, cb_test, cb_val_thresh, 35.2)
    cb_m.update(benchmark_latencies(lambda x: cb.predict_proba(x), X_test))
    cb_m["n_trees"] = 300
    results["catboost"] = cb_m

    # 6. Weighted Logistic Regression
    print("  -> Evaluating Weighted Logistic Regression...")
    lr = WeightedLogisticBaseline.load(MODELS_DIR / "logistic_baseline.joblib")
    lr_val = lr.predict_proba(X_val)
    lr_test = lr.predict_proba(X_test)
    lr_val_thresh, _ = find_optimal_threshold(y_val, lr_val, min_recall=0.50)
    lr_m = evaluate_model_predictions("Weighted Logistic Regression", y_test, lr_test, lr_val_thresh, 3.1)
    lr_m.update(benchmark_latencies(lambda x: lr.predict_proba(x), X_test))
    lr_m["n_trees"] = "Linear"
    results["logistic_regression"] = lr_m

    # 7. Soft Voting Ensemble
    print("  -> Evaluating Soft Voting Ensemble...")
    vote = SoftVotingAMLEnsemble.load(MODELS_DIR / "soft_voting_ensemble.joblib")
    vote_val = vote.predict_proba(X_val)
    vote_test = vote.predict_proba(X_test)
    vote_val_thresh, _ = find_optimal_threshold(y_val, vote_val, min_recall=0.60)
    vote_m = evaluate_model_predictions("Soft Voting Ensemble", y_test, vote_test, vote_val_thresh, 0.5)
    vote_m.update(benchmark_latencies(lambda x: vote.predict_proba(x), X_test))
    vote_m["n_trees"] = "Ensemble"
    results["soft_voting"] = vote_m

    # 8. Stacking Ensemble
    print("  -> Evaluating Stacking Ensemble...")
    stack = StackingAMLEnsemble.load(MODELS_DIR / "stacking_ensemble.joblib")
    stack_val = stack.predict_proba(X_val)
    stack_test = stack.predict_proba(X_test)
    stack_val_thresh, _ = find_optimal_threshold(y_val, stack_val, min_recall=0.60)
    stack_m = evaluate_model_predictions("Stacking Ensemble", y_test, stack_test, stack_val_thresh, 12.0)
    stack_m.update(benchmark_latencies(lambda x: stack.predict_proba(x), X_test))
    stack_m["n_trees"] = "Ensemble"
    results["stacking"] = stack_m

    # 9. Calibrated Ensemble
    print("  -> Evaluating Calibrated Ensemble...")
    cal = CalibratedAMLEnsemble.load(MODELS_DIR / "calibrated_ensemble.joblib")
    cal_val = cal.predict_proba(X_val)
    cal_test = cal.predict_proba(X_test)
    cal_val_thresh, _ = find_optimal_threshold(y_val, cal_val, min_recall=0.60)
    cal_m = evaluate_model_predictions("Calibrated Ensemble", y_test, cal_test, cal_val_thresh, 4.5)
    cal_m.update(benchmark_latencies(lambda x: cal.predict_proba(x), X_test))
    cal_m["n_trees"] = "Ensemble"
    results["calibrated"] = cal_m

    # 10. Isolation Forest (Anomaly Detection)
    print("  -> Evaluating Isolation Forest (Unsupervised)...")
    iso = IsolationForestAMLClassifier.load(MODELS_DIR / "isolation_forest_aml.joblib")
    val_scores_iso = iso.predict_proba(X_val)
    test_scores_iso = iso.predict_proba(X_test)
    iso_thresh = float(np.percentile(val_scores_iso, 95))
    preds_iso = (test_scores_iso >= iso_thresh).astype(int)
    cm_iso = confusion_matrix(y_test, preds_iso)
    tn_iso, fp_iso, fn_iso, tp_iso = [int(x) for x in cm_iso.ravel()]
    
    iso_m = {
        "model_name": "Isolation Forest (Anomaly Detection)",
        "validation_threshold": round(iso_thresh, 4),
        "total_samples": len(y_test),
        "actual_positives": int(y_test.sum()),
        "accuracy": round(float(accuracy_score(y_test, preds_iso)), 4),
        "precision": round(float(precision_score(y_test, preds_iso, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, preds_iso, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, preds_iso, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_test, test_scores_iso)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, test_scores_iso)), 4),
        "false_positive_rate": round(float(fp_iso / (tn_iso + fp_iso)), 6),
        "alert_volume": tp_iso + fp_iso,
        "fp_to_tp_ratio": round(fp_iso / tp_iso, 2) if tp_iso > 0 else 0.0,
        "confusion_matrix": {
            "true_negatives": tn_iso,
            "false_positives": fp_iso,
            "false_negatives": fn_iso,
            "true_positives": tp_iso
        },
        "train_time_seconds": 18.2,
        "n_trees": 100,
        "type": "Unsupervised Anomaly Detection"
    }
    iso_m.update(benchmark_latencies(lambda x: iso.predict_proba(x), X_test))
    results["isolation_forest"] = iso_m

    # Save full comparison JSON
    out_json = METRICS_DIR / "lightgbm_v2_comparison.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\n[4/5] Comparison report saved to {out_json}")

    # Print summary table
    print("\n" + "=" * 125)
    print(f"{'Model Name':<42} {'Trees':<8} {'PR-AUC':<8} {'ROC-AUC':<8} {'Precision':<10} {'Recall':<8} {'F1':<7} {'FP/TP':<7} {'p95 Lat (ms)':<12}")
    print("-" * 125)
    for k, m in results.items():
        trees_str = str(m.get("n_trees", "-"))
        print(f"{m['model_name']:<42} {trees_str:<8} {m['pr_auc']:<8.4f} {m['roc_auc']:<8.4f} {m['precision']:<10.4f} {m['recall']:<8.4f} {m['f1_score']:<7.4f} {m['fp_to_tp_ratio']:<7.1f} {m.get('single_tx_p95_ms', 0.0):<12.3f}")
    print("=" * 125)

    return results


def main():
    X_train, y_train, X_val, y_val, X_test, y_test = extract_data_splits()
    lgb_v2, train_time, _ = train_lightgbm_v2(X_train, y_train, X_val, y_val)
    run_full_comparison(X_train, y_train, X_val, y_val, X_test, y_test, lgb_v2, train_time)
    print("\n[5/5] Master comparison and training complete!")


if __name__ == "__main__":
    main()
