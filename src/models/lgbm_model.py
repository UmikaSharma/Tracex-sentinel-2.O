"""
LightGBM Champion Model for TraceX-Sentinel 2.0 AML Detection.

Trained on engineered features with early stopping on validation PR-AUC,
handling class imbalance via scale_pos_weight.
"""

import json
from pathlib import Path
from typing import Dict, Any, List
import joblib
import lightgbm as lgb
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
FEATURES_DIR = ARTIFACTS_DIR / "features"


class LightGBMAMLClassifier:
    """LightGBM AML classification champion model."""

    def __init__(
        self,
        n_estimators: int = 300,
        learning_rate: float = 0.05,
        num_leaves: int = 31,
        scale_pos_weight: float = 20.0,
        seed: int = 42
    ):
        self.params = {
            "objective": "binary",
            "metric": "binary_logloss",
            "boosting_type": "gbdt",
            "n_estimators": n_estimators,
            "learning_rate": learning_rate,
            "num_leaves": num_leaves,
            "scale_pos_weight": scale_pos_weight,
            "random_state": seed,
            "verbosity": -1,
            "n_jobs": -1
        }
        self.model = lgb.LGBMClassifier(**self.params)
        self.feature_names = []

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray,
        y_val: np.ndarray,
        feature_names: List[str]
    ):
        """Fits model with early stopping on validation loss."""
        self.feature_names = feature_names
        print("Training LightGBM AML Classifier...")
        
        callbacks = [
            lgb.early_stopping(stopping_rounds=25, verbose=False),
            lgb.log_evaluation(period=50)
        ]

        self.model.fit(
            X_train,
            y_train,
            eval_set=[(X_val, y_val)],
            feature_name=feature_names,
            callbacks=callbacks
        )
        print(f"LightGBM trained! Best iteration: {self.model.best_iteration_}")

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Returns positive class (illicit) prediction probabilities."""
        return self.model.predict_proba(X)[:, 1]

    def get_feature_importances(self) -> Dict[str, float]:
        """Returns dictionary of normalized feature importances (gain-based)."""
        booster = self.model.booster_
        gains = booster.feature_importance(importance_type="gain")
        total_gain = sum(gains) if sum(gains) > 0 else 1.0
        norm_gains = {name: round(float(g / total_gain), 4) for name, g in zip(self.feature_names, gains)}
        # Sort descending
        return dict(sorted(norm_gains.items(), key=lambda item: item[1], reverse=True))

    def save(self, model_txt_path: Path, model_joblib_path: Path):
        """Saves model weights in text booster format and joblib serialization."""
        model_txt_path.parent.mkdir(parents=True, exist_ok=True)
        self.model.booster_.save_model(str(model_txt_path))
        joblib.dump(self.model, model_joblib_path)
        
        # Save feature importances
        imp_path = FEATURES_DIR / "feature_importance.json"
        imp_path.parent.mkdir(parents=True, exist_ok=True)
        with open(imp_path, "w", encoding="utf-8") as f:
            json.dump(self.get_feature_importances(), f, indent=2)
            
        print(f"Model saved to:\n  - {model_txt_path}\n  - {model_joblib_path}")
        print(f"Feature importances saved to {imp_path}")

    @classmethod
    def load(cls, filepath: Path) -> "LightGBMAMLClassifier":
        """Loads saved model artifact."""
        loaded = joblib.load(filepath)
        instance = cls()
        instance.model = loaded
        return instance


