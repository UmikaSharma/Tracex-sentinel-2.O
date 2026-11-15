"""
Random Forest Classifier for AML Detection.
"""

import time
from pathlib import Path
from typing import Optional
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier


class RandomForestAMLClassifier:
    """Random Forest classifier with balanced subsampling for class imbalance."""

    def __init__(
        self,
        n_estimators: int = 150,
        max_depth: int = 14,
        min_samples_leaf: int = 4,
        random_state: int = 42,
        n_jobs: int = -1
    ):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.random_state = random_state
        self.n_jobs = n_jobs
        self.model = RandomForestClassifier(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            min_samples_leaf=self.min_samples_leaf,
            class_weight="balanced_subsample",
            random_state=self.random_state,
            n_jobs=self.n_jobs
        )

    def fit(self, X_train: np.ndarray, y_train: np.ndarray):
        """Fits Random Forest on training data."""
        self.model.fit(X_train, y_train)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Returns predicted probability for positive (illicit) class."""
        probs = self.model.predict_proba(X)
        if probs.shape[1] == 2:
            return probs[:, 1]
        return probs[:, 0]

    def save(self, path: Path):
        """Persists model artifact."""
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.model, path)
        print(f"Random Forest model saved to: {path}")

    @classmethod
    def load(cls, path: Path) -> "RandomForestAMLClassifier":
        """Loads saved model artifact."""
        instance = cls()
        instance.model = joblib.load(path)
        return instance

