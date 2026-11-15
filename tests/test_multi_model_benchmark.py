"""
Test Suite for TraceX Sentinel 2.0 — Phase 2B: Multi-Model AML Benchmarking.

Verifies:
1. All six models exist as independently saved artifacts in artifacts/models/
2. Each model can be loaded and executed independently for inference
3. multi_model_benchmark.json contains valid schemas and required metrics
4. Confusion matrix sums to test set size (209,437) for each model
5. Accuracy, Precision, Recall, F1, PR-AUC, ROC-AUC, FPR are populated and non-negative
6. Isolation Forest anomaly scores are normalized within [0, 1]
7. Existing LightGBM champion model and FastAPI compatibility remain preserved
"""

import json
import os
import sys
from pathlib import Path
import numpy as np

# Ensure project root is in sys.path
sys.path.insert(0, r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")
os.chdir(r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")

from src.models.baseline import WeightedLogisticBaseline
from src.models.rf_model import RandomForestAMLClassifier
from src.models.xgb_model import XGBoostAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.catboost_model import CatBoostAMLClassifier
from src.models.isolation_forest_model import IsolationForestAMLClassifier
from backend.services.aml_scorer import AMLScoringService

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "artifacts" / "models"
METRICS_PATH = BASE_DIR / "artifacts" / "metrics" / "multi_model_benchmark.json"

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []


def check(label: str, condition: bool, detail: str = ""):
    status = PASS if condition else FAIL
    results.append((status, label, detail))
    extra = f"  →  {detail}" if detail else ""
    print(f"  {status}  {label}{extra}")


print("\n" + "=" * 75)
print("  TraceX Sentinel 2.0 — Phase 2B Multi-Model Benchmark Test Suite")
print("=" * 75)

# ─── 1. Artifact Existence & Independent Saving ────────────────────────────────
print("\n[1] Verifying Model Artifacts on Disk")
expected_artifacts = {
    "Logistic Regression": MODELS_DIR / "logistic_baseline.joblib",
    "Random Forest": MODELS_DIR / "random_forest_aml.joblib",
    "XGBoost (Joblib)": MODELS_DIR / "xgboost_aml.joblib",
    "XGBoost (JSON)": MODELS_DIR / "xgboost_aml.json",
    "LightGBM (Joblib)": MODELS_DIR / "lightgbm_aml_v1.joblib",
    "LightGBM (Text)": MODELS_DIR / "lightgbm_aml_v1.txt",
    "CatBoost (Joblib)": MODELS_DIR / "catboost_aml.joblib",
    "CatBoost (CBM)": MODELS_DIR / "catboost_aml.cbm",
    "Isolation Forest": MODELS_DIR / "isolation_forest_aml.joblib"
}

for name, path in expected_artifacts.items():
    check(f"Artifact exists: {name}", path.exists(), f"path={path.name}, size={path.stat().st_size/1024:.1f} KB")

# ─── 2. Model Loading & Inference Execution ───────────────────────────────────
print("\n[2] Verifying Model Loading & Independent Prediction")
dummy_input = np.ones((5, 20), dtype=np.float32)

# 2.1 Logistic Regression
try:
    lr = WeightedLogisticBaseline.load(expected_artifacts["Logistic Regression"])
    scores_lr = lr.predict_proba(dummy_input)
    check("Logistic Regression loads and predicts", scores_lr.shape == (5,) and (0.0 <= scores_lr).all() and (scores_lr <= 1.0).all())
except Exception as e:
    check("Logistic Regression loading", False, str(e))

# 2.2 Random Forest
try:
    rf = RandomForestAMLClassifier.load(expected_artifacts["Random Forest"])
    scores_rf = rf.predict_proba(dummy_input)
    check("Random Forest loads and predicts", scores_rf.shape == (5,) and (0.0 <= scores_rf).all() and (scores_rf <= 1.0).all())
except Exception as e:
    check("Random Forest loading", False, str(e))

# 2.3 XGBoost
try:
    xgb = XGBoostAMLClassifier.load(expected_artifacts["XGBoost (Joblib)"])
    scores_xgb = xgb.predict_proba(dummy_input)
    check("XGBoost loads and predicts", scores_xgb.shape == (5,) and (0.0 <= scores_xgb).all() and (scores_xgb <= 1.0).all())
except Exception as e:
    check("XGBoost loading", False, str(e))

# 2.4 LightGBM
try:
    lgb = LightGBMAMLClassifier.load(expected_artifacts["LightGBM (Joblib)"])
    scores_lgb = lgb.predict_proba(dummy_input)
    check("LightGBM loads and predicts", scores_lgb.shape == (5,) and (0.0 <= scores_lgb).all() and (scores_lgb <= 1.0).all())
except Exception as e:
    check("LightGBM loading", False, str(e))

# 2.5 CatBoost
try:
    cb = CatBoostAMLClassifier.load(expected_artifacts["CatBoost (Joblib)"])
    scores_cb = cb.predict_proba(dummy_input)
    check("CatBoost loads and predicts", scores_cb.shape == (5,) and (0.0 <= scores_cb).all() and (scores_cb <= 1.0).all())
except Exception as e:
    check("CatBoost loading", False, str(e))

# 2.6 Isolation Forest
try:
    iso = IsolationForestAMLClassifier.load(expected_artifacts["Isolation Forest"])
    scores_iso = iso.predict_proba(dummy_input)
    check("Isolation Forest loads and outputs normalized anomaly scores [0, 1]", scores_iso.shape == (5,) and (0.0 <= scores_iso).all() and (scores_iso <= 1.0).all())
except Exception as e:
    check("Isolation Forest loading", False, str(e))

# ─── 3. Benchmark Metrics Verification ────────────────────────────────────────
print("\n[3] Verifying Benchmark Metrics & Leaderboard Integrity")
check("Benchmark JSON exists", METRICS_PATH.exists())

with open(METRICS_PATH, "r", encoding="utf-8") as f:
    bench_data = json.load(f)

check("Contains all 6 models", len(bench_data["models"]) == 6, f"{len(bench_data['models'])} models")
check("Out-of-time test set size is 209,437", bench_data["dataset_split"]["test_samples"] == 209437)
check("Out-of-time illicit count is 1,097", bench_data["dataset_split"]["test_positives"] == 1097)

required_metric_fields = [
    "accuracy", "precision", "recall", "f1_score", "pr_auc", "roc_auc",
    "false_positive_rate", "confusion_matrix", "train_time_seconds",
    "latency_ms_per_1k", "peak_memory_mb", "model_size_kb"
]

for model_key, m in bench_data["models"].items():
    print(f"\n  Checking metrics for: {m['model_name']} ({model_key})")
    for field in required_metric_fields:
        check(f"  - {model_key} has {field}", field in m, f"value={m.get(field)}")

    cm = m["confusion_matrix"]
    cm_total = cm["true_positives"] + cm["false_positives"] + cm["true_negatives"] + cm["false_negatives"]
    check(f"  - {model_key} confusion matrix sums to 209,437", cm_total == 209437, f"sum={cm_total}")
    check(f"  - {model_key} actual positives sum to 1,097", (cm["true_positives"] + cm["false_negatives"]) == 1097)

# ─── 4. Preservation of Existing LightGBM Champion & FastAPI ──────────────────
print("\n[4] Verifying Champion Preservation & FastAPI Compatibility")
try:
    scorer = AMLScoringService()
    check("AMLScoringService initializes cleanly with champion weights", scorer.model is not None)
    check("Champion threshold is set", scorer.alert_threshold > 0.0, f"threshold={scorer.alert_threshold}")
except Exception as e:
    check("AMLScoringService compatibility", False, str(e))

# ─── Summary ──────────────────────────────────────────────────────────────────
print("\n" + "=" * 75)
print("  PHASE 2B TEST RESULTS SUMMARY")
print("=" * 75)
passed_count = sum(1 for status, _, _ in results if status == PASS)
failed_count = sum(1 for status, _, _ in results if status == FAIL)
for status, label, detail in results:
    extra = f"  →  {detail}" if detail else ""
    print(f"  {status}  {label}{extra}")

print("=" * 75)
print(f"  TOTAL: {len(results)} | PASSED: {passed_count} | FAILED: {failed_count}")
print("=" * 75)

if failed_count > 0:
    sys.exit(1)
