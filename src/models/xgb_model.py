"""
XGBoost Classifier for AML Detection.
"""

from pathlib import Path
from typing import Optional
import joblib
import numpy as np
import xgboost as xgb


class XGBoostAMLClassifier:
    """XGBoost gradient boosted trees with positive class weighting."""

    def __init__(
        self,
        n_estimators: int = 300,
        learning_rate: float = 0.05,
        max_depth: int = 6,
        scale_pos_weight: float = 20.0,
        subsample: float = 0.8,
        colsample_bytree: float = 0.8,
        random_state: int = 42,
        n_jobs: int = -1
    ):
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.scale_pos_weight = scale_pos_weight
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.random_state = random_state
        self.n_jobs = n_jobs

        self.model = xgb.XGBClassifier(
            n_estimators=self.n_estimators,
            learning_rate=self.learning_rate,
            max_depth=self.max_depth,
            scale_pos_weight=self.scale_pos_weight,
            subsample=self.subsample,
            colsample_bytree=self.colsample_bytree,
            tree_method="hist",
            eval_metric="aucpr",
            random_state=self.random_state,
            n_jobs=self.n_jobs
        )

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: Optional[np.ndarray] = None,
        y_val: Optional[np.ndarray] = None
    ):
        """Fits XGBoost classifier with optional validation monitoring."""
        eval_set = [(X_val, y_val)] if X_val is not None and y_val is not None else None
        self.model.fit(
            X_train,
            y_train,
            eval_set=eval_set,
            verbose=False
        )

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Returns predicted probability for positive class."""
        probs = self.model.predict_proba(X)
        if probs.shape[1] == 2:
            return probs[:, 1]
        return probs[:, 0]

    def save(self, joblib_path: Path, json_path: Optional[Path] = None):
        """Persists model artifact."""
        joblib_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.model, joblib_path)
        if json_path is not None:
            self.model.save_model(str(json_path))
        print(f"XGBoost model saved to: {joblib_path}")

    @classmethod
    def load(cls, path: Path) -> "XGBoostAMLClassifier":
        """Loads saved model artifact."""
        instance = cls()
        instance.model = joblib.load(path)
        return instance

