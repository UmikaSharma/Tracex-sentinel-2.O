"""
Model Evaluation Suite for TraceX-Sentinel 2.0.

Computes comprehensive AML performance metrics:
- Precision, Recall, F1-Score
- PR-AUC (Average Precision)
- ROC-AUC
- Confusion Matrix (TP, FP, TN, FN)
- Optimal decision threshold tuning via Validation Precision-Recall curve
"""

import json
from pathlib import Path
from typing import Dict, Any, Tuple
import numpy as np
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
METRICS_DIR = BASE_DIR / "artifacts" / "metrics"
METRICS_PATH = METRICS_DIR / "evaluation_metrics.json"


def find_optimal_threshold(
    y_true: np.ndarray,
    y_scores: np.ndarray,
    min_recall: float = 0.50
) -> Tuple[float, float]:
    """
    Finds optimal classification threshold on validation set maximizing F1 score
    subject to a minimum recall constraint.
    """
    precisions, recalls, thresholds = precision_recall_curve(y_true, y_scores)
    
    # Avoid zero division
    f1_scores = 2 * (precisions * recalls) / np.maximum(precisions + recalls, 1e-9)
    
    # Filter by minimum recall constraint if feasible
    valid_idx = np.where(recalls[:-1] >= min_recall)[0]
    if len(valid_idx) > 0:
        best_local_idx = valid_idx[np.argmax(f1_scores[valid_idx])]
    else:
        best_local_idx = np.argmax(f1_scores[:-1])
        
    optimal_thresh = float(thresholds[best_local_idx])
    best_f1 = float(f1_scores[best_local_idx])
    return optimal_thresh, best_f1


def evaluate_predictions(
    y_true: np.ndarray,
    y_scores: np.ndarray,
    threshold: float = 0.5,
    model_name: str = "Model"
) -> Dict[str, Any]:
    """
    Computes full AML metrics suite given ground truth and prediction probabilities.
    """
    y_pred = (y_scores >= threshold).astype(int)
    
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    
    # PR-AUC and ROC-AUC
    try:
        pr_auc = average_precision_score(y_true, y_scores)
    except Exception:
        pr_auc = 0.0
        
    try:
        roc_auc = roc_auc_score(y_true, y_scores)
    except Exception:
        roc_auc = 0.0
        
    cm = confusion_matrix(y_true, y_pred)
    tn, fp, fn, tp = cm.ravel()
    
    fpr = float(fp / max(fp + tn, 1))
    acc = float((tp + tn) / max(len(y_true), 1))
    
    results = {
        "model_name": model_name,
        "threshold": round(float(threshold), 4),
        "total_samples": int(len(y_true)),
        "actual_positives": int(y_true.sum()),
        "predicted_positives": int(y_pred.sum()),
        "accuracy": round(float(acc), 4),
        "precision": round(float(prec), 4),
        "recall": round(float(rec), 4),
        "f1_score": round(float(f1), 4),
        "pr_auc": round(float(pr_auc), 4),
        "roc_auc": round(float(roc_auc), 4),
        "false_positive_rate": round(float(fpr), 6),
        "confusion_matrix": {
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
            "true_positives": int(tp)
        }
    }
    return results


def print_evaluation_summary(metrics: Dict[str, Any]):
    """Pretty prints metrics dictionary."""
    print("=" * 60)
    print(f"  EVALUATION SUMMARY: {metrics['model_name']}")
    print("=" * 60)
    print(f"  Operating Threshold:  {metrics['threshold']}")
    print(f"  Total Test Samples:   {metrics['total_samples']:,}")
    print(f"  Actual Illicit Cases: {metrics['actual_positives']:,}")
    print(f"  Alerted Cases (FP+TP):{metrics['predicted_positives']:,}")
    print("  --------------------------------------------------")
    print(f"  Accuracy:             {metrics.get('accuracy', 0.0):.4f}  ({metrics.get('accuracy', 0.0)*100:.2f}%)")
    print(f"  Precision:            {metrics['precision']:.4f}  ({metrics['precision']*100:.2f}%)")
    print(f"  Recall:               {metrics['recall']:.4f}  ({metrics['recall']*100:.2f}%)")
    print(f"  F1-Score:             {metrics['f1_score']:.4f}")
    print(f"  PR-AUC (Avg Prec):    {metrics['pr_auc']:.4f}")
    print(f"  ROC-AUC:              {metrics['roc_auc']:.4f}")
    print(f"  False Positive Rate:  {metrics['false_positive_rate']:.6f}")
    print("  --------------------------------------------------")
    cm = metrics["confusion_matrix"]
    print(f"  Confusion Matrix:     TP: {cm['true_positives']:,} | FP: {cm['false_positives']:,}")
    print(f"                        FN: {cm['false_negatives']:,} | TN: {cm['true_negatives']:,}")
    print("=" * 60)


def save_metrics_report(all_models_metrics: Dict[str, Any]):
    """Saves metrics dictionary to artifacts/metrics/evaluation_metrics.json."""
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(all_models_metrics, f, indent=2)
    print(f"Full metrics report saved to {METRICS_PATH}")

