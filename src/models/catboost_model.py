"""
CatBoost Classifier for AML Detection.
"""

from pathlib import Path
from typing import Optional
import joblib
import numpy as np
import catboost as cb


class CatBoostAMLClassifier:
    """CatBoost gradient boosted decision trees with positive class weighting."""

    def __init__(
        self,
        iterations: int = 300,
        learning_rate: float = 0.05,
        depth: int = 6,
        scale_pos_weight: float = 20.0,
        random_seed: int = 42,
        thread_count: int = -1
    ):
        self.iterations = iterations
        self.learning_rate = learning_rate
        self.depth = depth
        self.scale_pos_weight = scale_pos_weight
        self.random_seed = random_seed
        self.thread_count = thread_count

        self.model = cb.CatBoostClassifier(
            iterations=self.iterations,
            learning_rate=self.learning_rate,
            depth=self.depth,
            scale_pos_weight=self.scale_pos_weight,
            eval_metric="PRAUC",
            random_seed=self.random_seed,
            thread_count=self.thread_count,
            verbose=False
        )

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: Optional[np.ndarray] = None,
        y_val: Optional[np.ndarray] = None
    ):
        """Fits CatBoost model on training data."""
        eval_set = (X_val, y_val) if X_val is not None and y_val is not None else None
        self.model.fit(
            X_train,
            y_train,
            eval_set=eval_set,
            early_stopping_rounds=30,
            verbose=False
        )

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Returns predicted probability for positive class."""
        probs = self.model.predict_proba(X)
        if probs.shape[1] == 2:
            return probs[:, 1]
        return probs[:, 0]

    def save(self, joblib_path: Path, cbm_path: Optional[Path] = None):
        """Persists model artifact."""
        joblib_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.model, joblib_path)
        if cbm_path is not None:
            self.model.save_model(str(cbm_path))
        print(f"CatBoost model saved to: {joblib_path}")

    @classmethod
    def load(cls, path: Path) -> "CatBoostAMLClassifier":
        """Loads saved model artifact."""
        instance = cls()
        instance.model = joblib.load(path)
        return instance

