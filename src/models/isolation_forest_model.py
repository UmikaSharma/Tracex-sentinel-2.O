"""
Isolation Forest Unsupervised Anomaly Detection for AML.
"""

from pathlib import Path
from typing import Optional
import joblib
import numpy as np
from sklearn.ensemble import IsolationForest


class IsolationForestAMLClassifier:
    """
    Unsupervised Isolation Forest anomaly detection model.
    Trained without target labels on transaction features.
    Outputs normalized anomaly risk scores [0, 1].
    """

    def __init__(
        self,
        n_estimators: int = 150,
        max_samples: int = 10000,
        contamination: str = "auto",
        random_state: int = 42,
        n_jobs: int = -1
    ):
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state
        self.n_jobs = n_jobs

        self.model = IsolationForest(
            n_estimators=self.n_estimators,
            max_samples=self.max_samples,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=self.n_jobs
        )
        self.min_score: float = 0.0
        self.max_score: float = 1.0

    def fit(self, X_train: np.ndarray, y_train: Optional[np.ndarray] = None):
        """
        Fits Isolation Forest in strictly unsupervised fashion on X_train.
        y_train is ignored to guarantee zero label supervision.
        """
        self.model.fit(X_train)
        raw_train_scores = -self.model.score_samples(X_train)
        self.min_score = float(np.percentile(raw_train_scores, 1))
        self.max_score = float(np.percentile(raw_train_scores, 99))
        if self.max_score <= self.min_score:
            self.max_score = self.min_score + 1.0

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """
        Returns continuous anomaly score mapped to [0, 1].
        Higher score indicates higher anomaly / illicit risk.
        """
        raw_scores = -self.model.score_samples(X)
        norm_scores = (raw_scores - self.min_score) / (self.max_score - self.min_score)
        return np.clip(norm_scores, 0.0, 1.0).astype(np.float32)

    def save(self, path: Path):
        """Persists model artifact with calibration parameters."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "model": self.model,
            "min_score": self.min_score,
            "max_score": self.max_score,
            "config": {
                "n_estimators": self.n_estimators,
                "max_samples": self.max_samples,
                "contamination": self.contamination,
                "random_state": self.random_state
            }
        }
        joblib.dump(payload, path)
        print(f"Isolation Forest model saved to: {path}")

    @classmethod
    def load(cls, path: Path) -> "IsolationForestAMLClassifier":
        """Loads saved model artifact and calibration parameters."""
        data = joblib.load(path)
        instance = cls()
        if isinstance(data, dict):
            instance.model = data["model"]
            instance.min_score = data.get("min_score", 0.0)
            instance.max_score = data.get("max_score", 1.0)
        else:
            instance.model = data
        return instance

