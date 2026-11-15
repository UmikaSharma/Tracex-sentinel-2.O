"""
Unit and Integration Tests for Phase 2: AML Feature Engineering & Model Pipeline.
Validates model artifacts, inference capabilities, and evaluation metrics integrity.
"""

import json
import unittest
from pathlib import Path
import joblib
import lightgbm as lgb
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
FEATURES_DIR = ARTIFACTS_DIR / "features"
METRICS_DIR = ARTIFACTS_DIR / "metrics"


class TestModelPipeline(unittest.TestCase):
    """Test suite for Phase 2 ML components."""

    def test_01_feature_schema_exists_and_valid(self):
        """Verify feature schema is generated and defines 20 features."""
        schema_path = FEATURES_DIR / "feature_schema.json"
        self.assertTrue(schema_path.exists(), "feature_schema.json missing!")
        
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
            
        self.assertEqual(schema["feature_count"], 20)
        self.assertEqual(len(schema["features"]), 20)
        self.assertEqual(schema["target"], "Is Laundering")

    def test_02_model_artifacts_exist(self):
        """Verify all trained model weight files exist on disk."""
        lgb_txt = MODELS_DIR / "lightgbm_aml_v1.txt"
        lgb_joblib = MODELS_DIR / "lightgbm_aml_v1.joblib"
        lr_joblib = MODELS_DIR / "logistic_baseline.joblib"

        self.assertTrue(lgb_txt.exists(), "LightGBM txt model missing!")
        self.assertTrue(lgb_joblib.exists(), "LightGBM joblib model missing!")
        self.assertTrue(lr_joblib.exists(), "Logistic regression joblib missing!")

        self.assertGreater(lgb_txt.stat().st_size, 1000)
        self.assertGreater(lr_joblib.stat().st_size, 500)

    def test_03_lightgbm_inference(self):
        """Verify LightGBM model can load and run inference on dummy inputs."""
        lgb_txt = MODELS_DIR / "lightgbm_aml_v1.txt"
        bst = lgb.Booster(model_file=str(lgb_txt))
        
        # Create dummy test input (1 sample, 20 features)
        dummy_input = np.ones((2, 20), dtype=np.float32)
        preds = bst.predict(dummy_input)
        
        self.assertEqual(len(preds), 2)
        self.assertTrue(all(0.0 <= p <= 1.0 for p in preds))

    def test_04_logistic_inference(self):
        """Verify Logistic Regression pipeline can load and predict probabilities."""
        lr_joblib = MODELS_DIR / "logistic_baseline.joblib"
        data = joblib.load(lr_joblib)
        scaler = data["scaler"]
        model = data["model"]
        
        dummy_input = np.random.randn(5, 20)
        X_scaled = scaler.transform(dummy_input)
        probs = model.predict_proba(X_scaled)[:, 1]
        
        self.assertEqual(len(probs), 5)
        self.assertTrue(all(0.0 <= p <= 1.0 for p in probs))

    def test_05_evaluation_metrics_integrity(self):
        """Verify metrics report structure, bounds, and arithmetic consistency."""
        metrics_path = METRICS_DIR / "evaluation_metrics.json"
        self.assertTrue(metrics_path.exists(), "evaluation_metrics.json missing!")
        
        with open(metrics_path, "r", encoding="utf-8") as f:
            metrics = json.load(f)
            
        expected_models = ["rule_based_sentinel", "logistic_regression", "lightgbm_champion"]
        for m in expected_models:
            self.assertIn(m, metrics)
            m_data = metrics[m]
            
            # Metric bounds
            self.assertGreaterEqual(m_data["precision"], 0.0)
            self.assertLessEqual(m_data["precision"], 1.0)
            self.assertGreaterEqual(m_data["recall"], 0.0)
            self.assertLessEqual(m_data["recall"], 1.0)
            self.assertGreaterEqual(m_data["pr_auc"], 0.0)
            self.assertLessEqual(m_data["pr_auc"], 1.0)
            self.assertGreaterEqual(m_data["roc_auc"], 0.0)
            self.assertLessEqual(m_data["roc_auc"], 1.0)
            
            # Confusion matrix arithmetic
            cm = m_data["confusion_matrix"]
            total = cm["true_positives"] + cm["false_positives"] + cm["false_negatives"] + cm["true_negatives"]
            self.assertEqual(total, m_data["total_samples"])
            self.assertEqual(total, 209_437)

    def test_06_champion_superiority(self):
        """Verify LightGBM champion outperforms simple baselines on PR-AUC and ROC-AUC."""
        with open(METRICS_DIR / "evaluation_metrics.json", "r", encoding="utf-8") as f:
            metrics = json.load(f)
            
        lgb_prauc = metrics["lightgbm_champion"]["pr_auc"]
        lr_prauc = metrics["logistic_regression"]["pr_auc"]
        rule_prauc = metrics["rule_based_sentinel"]["pr_auc"]
        
        self.assertGreater(lgb_prauc, lr_prauc)
        self.assertGreater(lgb_prauc, rule_prauc)
        self.assertGreater(metrics["lightgbm_champion"]["roc_auc"], 0.90)


if __name__ == "__main__":
    unittest.main(verbosity=2)

