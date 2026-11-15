"""
TraceX-Sentinel 2.0: Master Training & Model Benchmark Pipeline.

Trains and evaluates:
1. Rule-Based Compliance Sentinel (Heuristic Baseline)
2. Class-Weighted Logistic Regression (Linear Baseline)
3. LightGBM Gradient Boosted Decision Trees (Champion Model)

On HI-Small with chronological train/validation/test splits,
logging all metrics, confusion matrices, and model weights to artifacts/.
"""

import json
import sys
import time
from pathlib import Path
import numpy as np

# Project imports
BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from src.models.baseline import RuleBasedSentinel, WeightedLogisticBaseline
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.evaluate import (
    evaluate_predictions,
    find_optimal_threshold,
    print_evaluation_summary,
    save_metrics_report
)

ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
METRICS_DIR = ARTIFACTS_DIR / "metrics"


def run_experiment(variant: str = "HI-Small") -> dict:
    """Executes the complete Phase 2 model development benchmark."""
    experiment_start = time.time()
    print("=" * 70)
    print(f"  TraceX-Sentinel 2.0: Phase 2 Benchmark on {variant}")
    print("=" * 70)

    # 1. Feature Engineering & Split Extraction
    fe = AMLFeatureEngineer(variant=variant)
    X_train, y_train, X_val, y_val, X_test, y_test = fe.extract_splits(
        train_end="2022-09-08 00:00:00",
        val_end="2022-09-10 00:00:00",
        train_neg_downsample_ratio=20.0,
        val_sample_size=100_000,
        seed=42
    )

    all_metrics = {}

    # -------------------------------------------------------------
    # 2. Benchmark Model 1: Rule-Based Compliance Sentinel
    # -------------------------------------------------------------
    print("\n>>> Evaluating Model 1: Rule-Based Compliance Sentinel...")
    rule_model = RuleBasedSentinel()
    
    val_scores_rule = rule_model.predict_proba(X_val, FEATURE_COLUMNS)
    test_scores_rule = rule_model.predict_proba(X_test, FEATURE_COLUMNS)
    
    # Threshold tuning on validation set
    rule_thresh, _ = find_optimal_threshold(y_val, val_scores_rule, min_recall=0.30)
    rule_metrics = evaluate_predictions(y_test, test_scores_rule, threshold=rule_thresh, model_name="Rule-Based Sentinel")
    print_evaluation_summary(rule_metrics)
    all_metrics["rule_based_sentinel"] = rule_metrics

    # -------------------------------------------------------------
    # 3. Benchmark Model 2: Class-Weighted Logistic Regression
    # -------------------------------------------------------------
    print("\n>>> Training Model 2: Class-Weighted Logistic Regression...")
    logistic_model = WeightedLogisticBaseline(c=1.0, seed=42)
    logistic_model.fit(X_train, y_train)
    
    val_scores_lr = logistic_model.predict_proba(X_val)
    test_scores_lr = logistic_model.predict_proba(X_test)
    
    lr_thresh, _ = find_optimal_threshold(y_val, val_scores_lr, min_recall=0.50)
    lr_metrics = evaluate_predictions(y_test, test_scores_lr, threshold=lr_thresh, model_name="Weighted Logistic Regression")
    print_evaluation_summary(lr_metrics)
    all_metrics["logistic_regression"] = lr_metrics
    
    # Save logistic model
    logistic_model.save(MODELS_DIR / "logistic_baseline.joblib")

    # -------------------------------------------------------------
    # 4. Champion Model 3: LightGBM Classifier
    # -------------------------------------------------------------
    print("\n>>> Training Model 3: LightGBM AML Classifier...")
    lgbm_model = LightGBMAMLClassifier(
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        scale_pos_weight=20.0,
        seed=42
    )
    lgbm_model.fit(X_train, y_train, X_val, y_val, FEATURE_COLUMNS)
    
    val_scores_lgb = lgbm_model.predict_proba(X_val)
    test_scores_lgb = lgbm_model.predict_proba(X_test)
    
    lgb_thresh, _ = find_optimal_threshold(y_val, val_scores_lgb, min_recall=0.60)
    lgb_metrics = evaluate_predictions(y_test, test_scores_lgb, threshold=lgb_thresh, model_name="LightGBM AML Classifier")
    print_evaluation_summary(lgb_metrics)
    all_metrics["lightgbm_champion"] = lgb_metrics
    
    # Save champion model weights
    lgbm_model.save(
        model_txt_path=MODELS_DIR / "lightgbm_aml_v1.txt",
        model_joblib_path=MODELS_DIR / "lightgbm_aml_v1.joblib"
    )

    # -------------------------------------------------------------
    # 5. Comparative Leaderboard
    # -------------------------------------------------------------
    print("\n" + "=" * 70)
    print("  PHASE 2 MODEL COMPARISON LEADERBOARD (Out-Of-Time Test Set)")
    print("=" * 70)
    print(f"{'Model':<30} {'PR-AUC':<10} {'F1-Score':<10} {'Precision':<10} {'Recall':<10} {'ROC-AUC':<10}")
    print("-" * 70)
    for key, m in all_metrics.items():
        print(f"{m['model_name']:<30} {m['pr_auc']:<10.4f} {m['f1_score']:<10.4f} {m['precision']:<10.4f} {m['recall']:<10.4f} {m['roc_auc']:<10.4f}")
    print("=" * 70)

    # 6. Save Reports and Run Metadata
    save_metrics_report(all_metrics)

    run_summary = {
        "variant": variant,
        "execution_time_seconds": round(time.time() - experiment_start, 2),
        "train_samples": int(len(y_train)),
        "val_samples": int(len(y_val)),
        "test_samples": int(len(y_test)),
        "champion_model": "lightgbm_champion",
        "champion_metrics": lgb_metrics,
        "top_features": list(lgbm_model.get_feature_importances().items())[:10]
    }
    summary_path = METRICS_DIR / "experiment_run_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(run_summary, f, indent=2)
    print(f"Run summary saved to {summary_path}")

    return run_summary


if __name__ == "__main__":
    run_experiment("HI-Small")
