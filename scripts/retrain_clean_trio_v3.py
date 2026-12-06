"""
TraceX-Sentinel 2.0 — Phase 1 Clean Supervised Trio v3 Retraining & Validation.

Trains and evaluates the Clean Supervised Trio (Random Forest, LightGBM,
Weighted Logistic Regression) on the corrected 20-feature pipeline where:
1. day_of_week uses ISO 0=Monday..6=Sunday (matching Python datetime.weekday()).
2. receiver_vol_sum_24h sums amount_paid (matching PostgreSQL Transaction.amount).

Preserves all previous v1/v2 artifacts untouched for rollback.
Preserves chronological splits and natural prevalence in validation and test sets.
Selects thresholds strictly on validation data before one-time held-out test evaluation.
"""

import json
import sys
import time
import warnings
from pathlib import Path
import duckdb
import joblib
import lightgbm as lgb
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from src.models.rf_model import RandomForestAMLClassifier
from src.models.baseline import WeightedLogisticBaseline

MODELS_DIR = BASE_DIR / "artifacts" / "models"
METRICS_DIR = BASE_DIR / "artifacts" / "metrics"
FEATURES_DIR = BASE_DIR / "artifacts" / "features"


def extract_chronological_splits():
    """Extracts chronological Train (20:1), Natural Validation, and Natural Test splits."""
    fe = AMLFeatureEngineer("HI-Small")
    fe.save_feature_schema()
    con = duckdb.connect()
    tbl = fe.materialize_features(con)
    cols_str = ", ".join(FEATURE_COLUMNS)

    # 1. Train (< 2022-09-08): 100% illicit + 20:1 clean reservoir sample
    train_pos = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp < '2022-09-08' AND is_laundering = 1"
    ).fetchall()
    n_train_pos = len(train_pos)
    train_neg = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp < '2022-09-08' AND is_laundering = 0 USING SAMPLE {n_train_pos * 20} (reservoir, 42)"
    ).fetchall()
    train_data = np.array(train_pos + train_neg, dtype=np.float32)
    rng = np.random.default_rng(42)
    rng.shuffle(train_data)
    X_train, y_train = train_data[:, :-1], train_data[:, -1].astype(np.int32)

    # 2. Natural-prevalence Validation (2022-09-08 <= t < 2022-09-10)
    val_records = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10'"
    ).fetchall()
    val_data = np.array(val_records, dtype=np.float32)
    X_val, y_val = val_data[:, :-1], val_data[:, -1].astype(np.int32)

    # 3. Natural-prevalence Held-Out Test (>= 2022-09-10)
    test_records = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp >= '2022-09-10'"
    ).fetchall()
    test_data = np.array(test_records, dtype=np.float32)
    X_test, y_test = test_data[:, :-1], test_data[:, -1].astype(np.int32)

    return X_train, y_train, X_val, y_val, X_test, y_test


def compute_metrics(y_true, y_scores, threshold: float, name: str):
    y_pred = (y_scores >= threshold).astype(int)
    tn, fp, fn, tp = [int(x) for x in confusion_matrix(y_true, y_pred).ravel()]
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    acc = float(accuracy_score(y_true, y_pred))
    pr_auc = float(average_precision_score(y_true, y_scores))
    roc_auc = float(roc_auc_score(y_true, y_scores))
    fpr = float(fp / (tn + fp)) if (tn + fp) > 0 else 0.0
    fp_to_tp = round(fp / tp, 2) if tp > 0 else None

    order = np.argsort(-y_scores)
    y_sorted = y_true[order]
    p_at_100 = float(y_sorted[:100].mean()) if len(y_sorted) >= 100 else float(y_sorted.mean())
    p_at_500 = float(y_sorted[:500].mean()) if len(y_sorted) >= 500 else float(y_sorted.mean())

    return {
        "model_name": name,
        "threshold": round(float(threshold), 4),
        "total_samples": int(len(y_true)),
        "actual_positives": int(y_true.sum()),
        "actual_negatives": int((y_true == 0).sum()),
        "prevalence": round(float(y_true.mean()), 6),
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "false_positive_rate": round(fpr, 6),
        "alert_volume": int(tp + fp),
        "fp_to_tp_ratio": fp_to_tp,
        "precision_at_100": round(p_at_100, 4),
        "precision_at_500": round(p_at_500, 4),
        "confusion_matrix": {
            "true_negatives": tn,
            "false_positives": fp,
            "false_negatives": fn,
            "true_positives": tp,
        },
    }


def benchmark_single_tx_latency(predict_fn, x_row):
    for _ in range(5):
        _ = predict_fn(x_row)
    latencies = []
    for _ in range(50):
        t0 = time.perf_counter()
        _ = predict_fn(x_row)
        latencies.append((time.perf_counter() - t0) * 1000.0)
    return {
        "single_tx_median_ms": round(float(np.median(latencies)), 4),
        "single_tx_p95_ms": round(float(np.percentile(latencies, 95)), 4),
    }


def main():
    print("=" * 75)
    print("  TRACEX SENTINEL 2.0 — CLEAN TRIO v3 RETRAINING & VALIDATION")
    print("=" * 75)

    X_train, y_train, X_val, y_val, X_test, y_test = extract_chronological_splits()
    print(f"Train: {len(y_train):,} ({int(y_train.sum()):,} illicit, {y_train.mean()*100:.2f}%)")
    print(f"Val:   {len(y_val):,} ({int(y_val.sum()):,} illicit, {y_val.mean()*100:.4f}% natural)")
    print(f"Test:  {len(y_test):,} ({int(y_test.sum()):,} illicit, {y_test.mean()*100:.4f}% natural)")

    # 1. Train Random Forest v3
    t0 = time.time()
    rf = RandomForestAMLClassifier(n_estimators=150, max_depth=14, min_samples_leaf=4, random_state=42, n_jobs=-1)
    rf.fit(X_train, y_train)
    rf_train_s = time.time() - t0
    rf.save(MODELS_DIR / "random_forest_aml_v3.joblib")

    # 2. Train LightGBM v3
    t0 = time.time()
    lgb_clf = lgb.LGBMClassifier(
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
        n_jobs=4,
    )
    lgb_clf.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        eval_metric="average_precision",
        callbacks=[lgb.early_stopping(stopping_rounds=30, verbose=False)],
    )
    lgb_train_s = time.time() - t0
    joblib.dump(lgb_clf, MODELS_DIR / "lightgbm_aml_v3.joblib")
    lgb_clf.booster_.save_model(str(MODELS_DIR / "lightgbm_aml_v3.txt"))
    print(f"LightGBM v3 trained in {lgb_train_s:.2f}s (best_iteration={lgb_clf.best_iteration_})")

    gains = lgb_clf.booster_.feature_importance(importance_type="gain")
    total_gain = sum(gains) if sum(gains) > 0 else 1.0
    imp_v3 = dict(
        sorted(
            {name: round(float(g / total_gain), 4) for name, g in zip(FEATURE_COLUMNS, gains)}.items(),
            key=lambda kv: kv[1],
            reverse=True,
        )
    )
    with open(FEATURES_DIR / "feature_importance_v3.json", "w", encoding="utf-8") as f:
        json.dump(imp_v3, f, indent=2)

    # 3. Train Weighted Logistic Regression v3
    t0 = time.time()
    lr = WeightedLogisticBaseline(c=1.0, seed=42)
    lr.fit(X_train, y_train)
    lr_train_s = time.time() - t0
    lr.save(MODELS_DIR / "logistic_baseline_v3.joblib")

    # 4. Validation-Only Weight Check & Threshold Selection (ZERO Test Exposure)
    rf_val = rf.predict_proba(X_val)
    lgb_val = lgb_clf.predict_proba(X_val)[:, 1]
    lr_val = lr.predict_proba(X_val)

    baseline_weights = (0.65, 0.30, 0.05)
    trio_val_base = baseline_weights[0] * rf_val + baseline_weights[1] * lgb_val + baseline_weights[2] * lr_val
    val_prauc_base = float(average_precision_score(y_val, trio_val_base))

    best_val_prauc = val_prauc_base
    best_weights = baseline_weights
    for w_rf in np.linspace(0.40, 0.85, 10):
        for w_lgb in np.linspace(0.10, 0.50, 9):
            w_lr = round(1.0 - w_rf - w_lgb, 4)
            if w_lr < 0.0 or w_lr > 0.20:
                continue
            v_score = w_rf * rf_val + w_lgb * lgb_val + w_lr * lr_val
            v_prauc = float(average_precision_score(y_val, v_score))
            if v_prauc > best_val_prauc:
                best_val_prauc = v_prauc
                best_weights = (round(float(w_rf), 2), round(float(w_lgb), 2), round(float(w_lr), 2))

    # Keep 0.65 / 0.30 / 0.05 unless simplex search yields a meaningful (>0.005) validation gain
    use_weights = best_weights if (best_val_prauc - val_prauc_base) > 0.005 else baseline_weights
    trio_val = use_weights[0] * rf_val + use_weights[1] * lgb_val + use_weights[2] * lr_val

    # Evaluate multiple candidate thresholds on validation ONLY
    prec_v, rec_v, thresh_v = precision_recall_curve(y_val, trio_val)
    f1_v = 2 * (prec_v * rec_v) / np.maximum(prec_v + rec_v, 1e-9)

    # Optimal F1 on natural-prevalence validation (Priority Alert)
    best_f1_idx = int(np.argmax(f1_v[:-1]))
    val_opt_alert_thresh = float(thresh_v[best_f1_idx])

    # High-recall surveillance threshold (Val Recall >= 0.75)
    rec75_idx = np.where(rec_v[:-1] >= 0.75)[0]
    surv_idx = int(rec75_idx[np.argmax(f1_v[rec75_idx])]) if len(rec75_idx) > 0 else best_f1_idx
    val_surv_thresh = float(thresh_v[surv_idx])

    val_candidates = []
    for label, th in [
        ("Val F1-Optimal (Priority)", val_opt_alert_thresh),
        ("Val Recall>=75% (Surveillance)", val_surv_thresh),
        ("Legacy Priority (0.7779)", 0.7779),
        ("Legacy Surveillance (0.4059)", 0.4059),
    ]:
        val_candidates.append({"policy": label, **compute_metrics(y_val, trio_val, th, "Clean Trio v3 (Val)")})

    # 5. Frozen One-Time Held-Out Test Evaluation
    rf_test = rf.predict_proba(X_test)
    lgb_test = lgb_clf.predict_proba(X_test)[:, 1]
    lr_test = lr.predict_proba(X_test)
    trio_test = use_weights[0] * rf_test + use_weights[1] * lgb_test + use_weights[2] * lr_test

    lat_rf = benchmark_single_tx_latency(lambda x: rf.predict_proba(x), X_test[:1])
    lat_lgb = benchmark_single_tx_latency(lambda x: lgb_clf.predict_proba(x)[:, 1], X_test[:1])
    lat_lr = benchmark_single_tx_latency(lambda x: lr.predict_proba(x), X_test[:1])
    lat_trio = benchmark_single_tx_latency(
        lambda x: use_weights[0] * rf.predict_proba(x) + use_weights[1] * lgb_clf.predict_proba(x)[:, 1] + use_weights[2] * lr.predict_proba(x),
        X_test[:1],
    )

    report = {
        "schema_version": "2.1",
        "splits": {
            "train": {"rows": int(len(y_train)), "illicit": int(y_train.sum()), "clean": int((y_train == 0).sum())},
            "validation": {"rows": int(len(y_val)), "illicit": int(y_val.sum()), "clean": int((y_val == 0).sum()), "prevalence": round(float(y_val.mean()), 6)},
            "test": {"rows": int(len(y_test)), "illicit": int(y_test.sum()), "clean": int((y_test == 0).sum()), "prevalence": round(float(y_test.mean()), 6)},
        },
        "weights": {
            "baseline_065_030_005_val_pr_auc": round(val_prauc_base, 4),
            "simplex_best_weights": best_weights,
            "simplex_best_val_pr_auc": round(best_val_prauc, 4),
            "selected_weights": {"random_forest": use_weights[0], "lightgbm_v3": use_weights[1], "logistic_regression": use_weights[2]},
        },
        "validation_thresholds": val_candidates,
        "frozen_thresholds": {
            "alert_threshold": round(val_opt_alert_thresh, 4),
            "surveillance_threshold": round(val_surv_thresh, 4),
        },
        "test_results": {
            "clean_trio_v3_val_alert_thresh": {
                **compute_metrics(y_test, trio_test, val_opt_alert_thresh, "Clean Supervised Trio v3"),
                "brier_score": round(float(brier_score_loss(y_test, trio_test)), 6),
                **lat_trio,
            },
            "clean_trio_v3_val_surv_thresh": {
                **compute_metrics(y_test, trio_test, val_surv_thresh, "Clean Supervised Trio v3 (Surveillance)"),
            },
            "clean_trio_v3_at_07779": {
                **compute_metrics(y_test, trio_test, 0.7779, "Clean Supervised Trio v3 (@0.7779)"),
            },
            "random_forest_v3": {
                **compute_metrics(y_test, rf_test, val_opt_alert_thresh, "Random Forest v3"),
                "train_time_s": round(rf_train_s, 2),
                **lat_rf,
            },
            "lightgbm_v3": {
                **compute_metrics(y_test, lgb_test, val_opt_alert_thresh, "LightGBM v3"),
                "n_trees": int(lgb_clf.best_iteration_),
                "train_time_s": round(lgb_train_s, 2),
                **lat_lgb,
            },
            "logistic_regression_v3": {
                **compute_metrics(y_test, lr_test, val_opt_alert_thresh, "Weighted Logistic Regression v3"),
                "train_time_s": round(lr_train_s, 2),
                **lat_lr,
            },
        },
    }

    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = METRICS_DIR / "clean_trio_v3_report.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"\nReport saved to {out_path}")
    print(json.dumps(report["frozen_thresholds"], indent=2))
    print(json.dumps(report["test_results"]["clean_trio_v3_val_alert_thresh"], indent=2))


if __name__ == "__main__":
    main()
