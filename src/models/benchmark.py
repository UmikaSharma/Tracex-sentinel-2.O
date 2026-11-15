"""
TraceX-Sentinel 2.0 — Phase 2B: Multi-Model AML Benchmarking Pipeline.

Benchmarks six machine learning models:
1. Logistic Regression (Linear baseline with class weights)
2. Random Forest (Ensemble bagging with balanced subsampling)
3. XGBoost (Extreme gradient boosted trees)
4. LightGBM (Existing champion gradient boosted trees)
5. CatBoost (Categorical gradient boosting with balanced weighting)
6. Isolation Forest (Unsupervised tree anomaly detection)

Strictly enforces:
- Identical 20 leakage-safe feature inputs
- Exact chronological HI-Small train/val/test splits
- Zero lookahead into out-of-time test set
- Threshold tuning on validation set only
- Comprehensive metrics: Accuracy, Precision, Recall, F1, PR-AUC, ROC-AUC, FPR, Confusion Matrix
- Computational profiling: Train time, Inference latency, RAM usage, Model file size
"""

import gc
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, Any, Tuple
import numpy as np
import psutil

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from src.models.baseline import WeightedLogisticBaseline
from src.models.rf_model import RandomForestAMLClassifier
from src.models.xgb_model import XGBoostAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.catboost_model import CatBoostAMLClassifier
from src.models.isolation_forest_model import IsolationForestAMLClassifier
from src.models.evaluate import (
    evaluate_predictions,
    find_optimal_threshold,
    print_evaluation_summary
)

ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
METRICS_DIR = ARTIFACTS_DIR / "metrics"


def get_process_memory_mb() -> float:
    """Returns current process Resident Set Size (RSS) memory in megabytes."""
    gc.collect()
    process = psutil.Process(os.getpid())
    return process.memory_info().rss / (1024 * 1024)


def get_file_size_kb(filepath: Path) -> float:
    """Returns file size in kilobytes."""
    if filepath.exists():
        return filepath.stat().st_size / 1024
    return 0.0


def run_benchmark(variant: str = "HI-Small") -> Dict[str, Any]:
    """
    Executes the multi-model benchmark on the specified dataset variant.
    """
    bench_start = time.time()
    print("=" * 75)
    print(f"  TRACE X SENTINEL 2.0 — PHASE 2B: MULTI-MODEL AML BENCHMARK")
    print(f"  Dataset Variant: {variant}")
    print(f"  System: {os.cpu_count()} CPU cores | {psutil.virtual_memory().total / (1024**3):.1f} GB RAM")
    print("=" * 75)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    METRICS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Feature Engineering & Split Extraction
    print("\n[Data] Extracting chronological feature splits using DuckDB...")
    fe = AMLFeatureEngineer(variant=variant)
    X_train, y_train, X_val, y_val, X_test, y_test = fe.extract_splits(
        train_end="2022-09-08 00:00:00",
        val_end="2022-09-10 00:00:00",
        train_neg_downsample_ratio=20.0,
        val_sample_size=100_000,
        seed=42
    )

    test_samples = len(y_test)
    test_positives = int(y_test.sum())
    print(f"[Data] Test split: {test_samples:,} records | {test_positives:,} illicit ({test_positives/test_samples*100:.3f}% natural rate)\n")

    benchmark_results = {}

    # Helper function to evaluate and record a model
    def profile_and_eval(
        model_key: str,
        model_name: str,
        model_obj,
        fit_fn,
        predict_fn,
        save_fn,
        artifact_path: Path,
        min_recall: float = 0.50,
        is_unsupervised: bool = False
    ) -> Dict[str, Any]:
        print("-" * 75)
        print(f">>> Benchmarking: {model_name} ({'Unsupervised' if is_unsupervised else 'Supervised'})...")
        print("-" * 75)

        # Measure Training Time and Memory
        mem_before = get_process_memory_mb()
        t0 = time.time()
        fit_fn()
        train_time = time.time() - t0
        mem_after = get_process_memory_mb()
        mem_delta = max(mem_after - mem_before, 0.0)

        # Validation Threshold Tuning (strictly on X_val, zero test touch)
        val_scores = predict_fn(X_val)
        val_thresh, val_f1 = find_optimal_threshold(y_val, val_scores, min_recall=min_recall)
        print(f"  [Validation] Optimal threshold: {val_thresh:.4f} (Val F1: {val_f1:.4f})")

        # Test Inference & Latency (on full untouched 209,437 out-of-time test set)
        t_infer_start = time.time()
        test_scores = predict_fn(X_test)
        inference_time = time.time() - t_infer_start
        latency_ms_per_1k = (inference_time / test_samples) * 1000 * 1000

        # Evaluate Metrics
        metrics = evaluate_predictions(
            y_test,
            test_scores,
            threshold=val_thresh,
            model_name=model_name
        )

        # Persist Model Artifact
        save_fn()
        model_size_kb = get_file_size_kb(artifact_path)

        # Record Resource & Efficiency Metrics
        metrics["model_key"] = model_key
        metrics["type"] = "Unsupervised Anomaly Detection" if is_unsupervised else "Supervised Classifier"
        metrics["train_time_seconds"] = round(train_time, 2)
        metrics["inference_time_seconds"] = round(inference_time, 2)
        metrics["latency_ms_per_1k"] = round(latency_ms_per_1k, 2)
        metrics["peak_memory_mb"] = round(mem_after, 2)
        metrics["model_size_kb"] = round(model_size_kb, 2)
        metrics["validation_threshold"] = round(float(val_thresh), 4)
        metrics["validation_f1"] = round(float(val_f1), 4)

        print_evaluation_summary(metrics)
        print(f"  Training Time:        {train_time:.2f}s")
        print(f"  Inference (209k rows):{inference_time:.2f}s  ({latency_ms_per_1k:.2f} ms / 1,000 tx)")
        print(f"  Memory Footprint:     {mem_after:.1f} MB (Delta: {mem_delta:.1f} MB)")
        print(f"  Model Size:           {model_size_kb:.1f} KB")

        benchmark_results[model_key] = metrics
        return metrics

    # -------------------------------------------------------------------------
    # 1. Model 1: Weighted Logistic Regression (Linear Baseline)
    # -------------------------------------------------------------------------
    lr_model = WeightedLogisticBaseline(c=1.0, seed=42)
    lr_path = MODELS_DIR / "logistic_baseline.joblib"
    profile_and_eval(
        model_key="logistic_regression",
        model_name="Weighted Logistic Regression",
        model_obj=lr_model,
        fit_fn=lambda: lr_model.fit(X_train, y_train),
        predict_fn=lambda X: lr_model.predict_proba(X),
        save_fn=lambda: lr_model.save(lr_path),
        artifact_path=lr_path,
        min_recall=0.50
    )

    # -------------------------------------------------------------------------
    # 2. Model 2: Random Forest
    # -------------------------------------------------------------------------
    rf_model = RandomForestAMLClassifier(
        n_estimators=150,
        max_depth=14,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1
    )
    rf_path = MODELS_DIR / "random_forest_aml.joblib"
    profile_and_eval(
        model_key="random_forest",
        model_name="Random Forest",
        model_obj=rf_model,
        fit_fn=lambda: rf_model.fit(X_train, y_train),
        predict_fn=lambda X: rf_model.predict_proba(X),
        save_fn=lambda: rf_model.save(rf_path),
        artifact_path=rf_path,
        min_recall=0.50
    )

    # -------------------------------------------------------------------------
    # 3. Model 3: XGBoost Classifier
    # -------------------------------------------------------------------------
    xgb_model = XGBoostAMLClassifier(
        n_estimators=300,
        learning_rate=0.05,
        max_depth=6,
        scale_pos_weight=20.0,
        random_state=42,
        n_jobs=-1
    )
    xgb_path = MODELS_DIR / "xgboost_aml.joblib"
    xgb_json = MODELS_DIR / "xgboost_aml.json"
    profile_and_eval(
        model_key="xgboost",
        model_name="XGBoost Classifier",
        model_obj=xgb_model,
        fit_fn=lambda: xgb_model.fit(X_train, y_train, X_val, y_val),
        predict_fn=lambda X: xgb_model.predict_proba(X),
        save_fn=lambda: xgb_model.save(xgb_path, xgb_json),
        artifact_path=xgb_path,
        min_recall=0.60
    )

    # -------------------------------------------------------------------------
    # 4. Model 4: LightGBM Classifier (Existing Champion)
    # -------------------------------------------------------------------------
    lgb_model = LightGBMAMLClassifier(
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        scale_pos_weight=20.0,
        seed=42
    )
    lgb_joblib = MODELS_DIR / "lightgbm_aml_v1.joblib"
    lgb_txt = MODELS_DIR / "lightgbm_aml_v1.txt"
    profile_and_eval(
        model_key="lightgbm",
        model_name="LightGBM Classifier (Champion)",
        model_obj=lgb_model,
        fit_fn=lambda: lgb_model.fit(X_train, y_train, X_val, y_val, FEATURE_COLUMNS),
        predict_fn=lambda X: lgb_model.predict_proba(X),
        save_fn=lambda: lgb_model.save(lgb_txt, lgb_joblib),
        artifact_path=lgb_joblib,
        min_recall=0.60
    )

    # -------------------------------------------------------------------------
    # 5. Model 5: CatBoost Classifier
    # -------------------------------------------------------------------------
    cb_model = CatBoostAMLClassifier(
        iterations=300,
        learning_rate=0.05,
        depth=6,
        scale_pos_weight=20.0,
        random_seed=42,
        thread_count=-1
    )
    cb_path = MODELS_DIR / "catboost_aml.joblib"
    cb_cbm = MODELS_DIR / "catboost_aml.cbm"
    profile_and_eval(
        model_key="catboost",
        model_name="CatBoost Classifier",
        model_obj=cb_model,
        fit_fn=lambda: cb_model.fit(X_train, y_train, X_val, y_val),
        predict_fn=lambda X: cb_model.predict_proba(X),
        save_fn=lambda: cb_model.save(cb_path, cb_cbm),
        artifact_path=cb_path,
        min_recall=0.60
    )

    # -------------------------------------------------------------------------
    # 6. Model 6: Isolation Forest (Unsupervised Anomaly Detection)
    # -------------------------------------------------------------------------
    if_model = IsolationForestAMLClassifier(
        n_estimators=150,
        max_samples=10000,
        contamination="auto",
        random_state=42,
        n_jobs=-1
    )
    if_path = MODELS_DIR / "isolation_forest_aml.joblib"
    profile_and_eval(
        model_key="isolation_forest",
        model_name="Isolation Forest (Unsupervised)",
        model_obj=if_model,
        fit_fn=lambda: if_model.fit(X_train),  # strictly unsupervised on features
        predict_fn=lambda X: if_model.predict_proba(X),
        save_fn=lambda: if_model.save(if_path),
        artifact_path=if_path,
        min_recall=0.20,
        is_unsupervised=True
    )

    # -------------------------------------------------------------------------
    # Comparison Leaderboard & Saving Reports
    # -------------------------------------------------------------------------
    total_elapsed = time.time() - bench_start
    print("\n" + "=" * 105)
    print("  TRACE X SENTINEL 2.0 — PHASE 2B: MULTI-MODEL BENCHMARK LEADERBOARD (Out-Of-Time Test Set)")
    print("=" * 105)
    header = f"{'Model':<30} {'PR-AUC':<8} {'F1':<8} {'Recall':<8} {'Prec':<8} {'ROC-AUC':<8} {'Accuracy':<9} {'Train(s)':<9} {'Lat(ms)':<8}"
    print(header)
    print("-" * 105)

    # Sort leaderboard by PR-AUC descending
    sorted_results = sorted(
        benchmark_results.values(),
        key=lambda m: m["pr_auc"],
        reverse=True
    )

    for r in sorted_results:
        print(
            f"{r['model_name']:<30} "
            f"{r['pr_auc']:<8.4f} "
            f"{r['f1_score']:<8.4f} "
            f"{r['recall']:<8.4f} "
            f"{r['precision']:<8.4f} "
            f"{r['roc_auc']:<8.4f} "
            f"{r['accuracy']:<9.4f} "
            f"{r['train_time_seconds']:<9.2f} "
            f"{r['latency_ms_per_1k']:<8.2f}"
        )
    print("=" * 105)

    # Persist JSON report
    report_data = {
        "variant": variant,
        "benchmark_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_elapsed_seconds": round(total_elapsed, 2),
        "dataset_split": {
            "train_samples": int(len(y_train)),
            "train_positives": int(y_train.sum()),
            "val_samples": int(len(y_val)),
            "val_positives": int(y_val.sum()),
            "test_samples": int(len(y_test)),
            "test_positives": int(y_test.sum())
        },
        "leaderboard_ranked_by_pr_auc": [r["model_name"] for r in sorted_results],
        "models": benchmark_results
    }

    report_path = METRICS_DIR / "multi_model_benchmark.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
    print(f"\nBenchmark results saved to: {report_path}")

    return report_data


if __name__ == "__main__":
    run_benchmark("HI-Small")

