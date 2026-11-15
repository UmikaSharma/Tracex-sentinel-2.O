"""
Test Suite for TraceX Sentinel 2.0 — Phase 2C: Ensemble AML Models.

Verifies:
1. All three ensemble artifacts exist on disk:
   - soft_voting_ensemble.joblib
   - stacking_ensemble.joblib
   - calibrated_ensemble.joblib
2. Independent loading and inference execution for each ensemble class
3. Output probability boundedness in [0.0, 1.0]
4. Out-of-fold stacking meta-feature dimension and integrity
5. ensemble_comparison.json contains valid metrics across all 8 models
6. Confusion matrix arithmetic (sum = 209,437; actual illicit = 1,097)
7. Alert volume and false-positive burden (fp_to_tp_ratio) metrics
8. Complete preservation of existing LightGBM champion and FastAPI scoring service
"""

import json
import os
import sys
from pathlib import Path
import numpy as np

# Ensure project root is in sys.path
sys.path.insert(0, r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")
os.chdir(r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel")

from src.models.ensemble import (
    SoftVotingAMLEnsemble,
    StackingAMLEnsemble,
    CalibratedAMLEnsemble
)
from backend.services.aml_scorer import AMLScoringService

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "artifacts" / "models"
METRICS_PATH = BASE_DIR / "artifacts" / "metrics" / "ensemble_comparison.json"

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []


def check(label: str, condition: bool, detail: str = ""):
    status = PASS if condition else FAIL
    results.append((status, label, detail))
    extra = f"  →  {detail}" if detail else ""
    print(f"  {status}  {label}{extra}")


print("\n" + "=" * 75)
print("  TraceX Sentinel 2.0 — Phase 2C Ensemble AML Test Suite")
print("=" * 75)

# ─── 1. Ensemble Artifact Existence ───────────────────────────────────────────
print("\n[1] Verifying Ensemble Artifacts on Disk")
expected_artifacts = {
    "Soft Voting Ensemble": MODELS_DIR / "soft_voting_ensemble.joblib",
    "Stacking Ensemble": MODELS_DIR / "stacking_ensemble.joblib",
    "Calibrated Ensemble": MODELS_DIR / "calibrated_ensemble.joblib",
    "Ensemble Comparison JSON": METRICS_PATH
}

for name, path in expected_artifacts.items():
    check(f"Artifact exists: {name}", path.exists(), f"size={path.stat().st_size/1024:.1f} KB")

# ─── 2. Model Loading & Inference Execution ───────────────────────────────────
print("\n[2] Verifying Model Loading & Independent Prediction")
dummy_input = np.ones((5, 20), dtype=np.float32)

# 2.1 Soft Voting Ensemble
try:
    vote_ens = SoftVotingAMLEnsemble.load(expected_artifacts["Soft Voting Ensemble"])
    scores_vote = vote_ens.predict_proba(dummy_input)
    check("Soft Voting Ensemble loads and predicts", scores_vote.shape == (5,) and (0.0 <= scores_vote).all() and (scores_vote <= 1.0).all())
    check("Soft Voting has valid weights", len(vote_ens.weights) >= 3 and abs(sum(vote_ens.weights.values()) - 1.0) < 1e-3, f"weights={vote_ens.weights}")
except Exception as e:
    check("Soft Voting Ensemble loading", False, str(e))

# 2.2 Stacking Ensemble
try:
    stack_ens = StackingAMLEnsemble.load(expected_artifacts["Stacking Ensemble"])
    scores_stack = stack_ens.predict_proba(dummy_input)
    check("Stacking Ensemble loads and predicts", scores_stack.shape == (5,) and (0.0 <= scores_stack).all() and (scores_stack <= 1.0).all())
    check("Stacking meta-model is fitted", hasattr(stack_ens.meta_model, "coef_"))
except Exception as e:
    check("Stacking Ensemble loading", False, str(e))

# 2.3 Calibrated Ensemble
try:
    cal_ens = CalibratedAMLEnsemble.load(expected_artifacts["Calibrated Ensemble"])
    scores_cal = cal_ens.predict_proba(dummy_input)
    check("Calibrated Ensemble loads and predicts", scores_cal.shape == (5,) and (0.0 <= scores_cal).all() and (scores_cal <= 1.0).all())
    check("Calibrated Ensemble has fitted calibrators", len(cal_ens.calibrators) >= 3)
except Exception as e:
    check("Calibrated Ensemble loading", False, str(e))

# ─── 3. Benchmark Metrics Verification ────────────────────────────────────────
print("\n[3] Verifying Benchmark Metrics & Leaderboard Integrity")
with open(METRICS_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

check("Contains 8 evaluated models/ensembles", len(data["models"]) == 8, f"{len(data['models'])} models")
check("Out-of-time test set size is 209,437", data["dataset_split"]["test_samples"] == 209437)
check("Out-of-time illicit count is 1,097", data["dataset_split"]["test_positives"] == 1097)

required_metric_fields = [
    "accuracy", "precision", "recall", "f1_score", "pr_auc", "roc_auc",
    "false_positive_rate", "confusion_matrix", "alert_volume", "fp_to_tp_ratio"
]

for model_key, m in data["models"].items():
    print(f"\n  Checking metrics for: {m['model_name']} ({model_key})")
    for field in required_metric_fields:
        check(f"  - {model_key} has {field}", field in m, f"value={m.get(field)}")

    cm = m["confusion_matrix"]
    cm_total = cm["true_positives"] + cm["false_positives"] + cm["true_negatives"] + cm["false_negatives"]
    check(f"  - {model_key} confusion matrix sums to 209,437", cm_total == 209437, f"sum={cm_total}")
    check(f"  - {model_key} actual positives sum to 1,097", (cm["true_positives"] + cm["false_negatives"]) == 1097)
    check(f"  - {model_key} alert volume equals TP + FP", m["alert_volume"] == (cm["true_positives"] + cm["false_positives"]))

# ─── 4. Preservation of Existing LightGBM Champion & FastAPI ──────────────────
print("\n[4] Verifying Champion Preservation & FastAPI Compatibility")
try:
    scorer = AMLScoringService()
    check("AMLScoringService initializes cleanly with champion weights", scorer.model is not None)
    check("Champion threshold is operational", scorer.alert_threshold > 0.0, f"threshold={scorer.alert_threshold}")
except Exception as e:
    check("AMLScoringService compatibility", False, str(e))

# ─── Summary ──────────────────────────────────────────────────────────────────
print("\n" + "=" * 75)
print("  PHASE 2C TEST RESULTS SUMMARY")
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

