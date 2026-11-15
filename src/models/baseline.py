"""
Baseline Models for TraceX-Sentinel 2.0.

1. Rule-Based Compliance Sentinel: Deterministic AML compliance heuristic baseline.
2. Class-Weighted Logistic Regression: Convex linear baseline with standard scaling.
"""

import json
from pathlib import Path
from typing import Dict, Any, Tuple
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"


class RuleBasedSentinel:
    """
    Industry-standard compliance rule baseline.
    Flags transactions matching heuristic criteria without machine learning.
    """

    def __init__(
        self,
        high_amount_threshold: float = 9.21, # ln(10000) ~ 9.21
        velocity_threshold: int = 4,
        volume_threshold: float = 50000.0
    ):
        self.high_amount_threshold = high_amount_threshold
        self.velocity_threshold = velocity_threshold
        self.volume_threshold = volume_threshold

    def predict_proba(self, X: np.ndarray, feature_names: list) -> np.ndarray:
        """
        Computes heuristic risk score [0.0, 1.0] based on rule triggers.
        """
        # Map feature indices
        f_idx = {name: i for i, name in enumerate(feature_names)}
        
        log_amt = X[:, f_idx["log_amount_paid"]]
        is_cross_curr = X[:, f_idx["is_cross_currency"]]
        is_btc = X[:, f_idx["is_bitcoin"]]
        sender_v24 = X[:, f_idx["sender_tx_count_24h"]]
        sender_vol24 = X[:, f_idx["sender_vol_sum_24h"]]
        flow_thru = np.abs(X[:, f_idx["flow_through_ratio"]])

        # Score composition based on weighted rules
        score = np.zeros(len(X), dtype=np.float32)

        # Rule 1: High velocity + high amount
        r1 = (sender_v24 >= self.velocity_threshold) & (log_amt >= self.high_amount_threshold)
        score += np.where(r1, 0.40, 0.0)

        # Rule 2: High 24h total volume
        r2 = sender_vol24 >= self.volume_threshold
        score += np.where(r2, 0.25, 0.0)

        # Rule 3: Cross currency or crypto movement
        r3 = (is_cross_curr == 1) | (is_btc == 1)
        score += np.where(r3, 0.20, 0.0)

        # Rule 4: High velocity pass-through (low flow-through delta)
        r4 = (flow_thru <= 0.15) & (sender_v24 >= 2)
        score += np.where(r4, 0.15, 0.0)

        return np.clip(score, 0.0, 1.0)


class WeightedLogisticBaseline:
    """Class-weighted linear classification baseline."""

    def __init__(self, c: float = 1.0, seed: int = 42):
        self.c = c
        self.seed = seed
        self.scaler = StandardScaler()
        self.model = LogisticRegression(
            C=self.c,
            class_weight="balanced",
            max_iter=1000,
            random_state=self.seed,
            solver="lbfgs"
        )

    def fit(self, X_train: np.ndarray, y_train: np.ndarray):
        """Fits scaler and weighted logistic model."""
        X_scaled = self.scaler.fit_transform(X_train)
        self.model.fit(X_scaled, y_train)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Returns positive class probabilities."""
        X_scaled = self.scaler.transform(X)
        return self.model.predict_proba(X_scaled)[:, 1]

    def save(self, filepath: Path):
        """Saves scaler and model."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"scaler": self.scaler, "model": self.model}, filepath)
        print(f"Logistic baseline saved to {filepath}")

    @classmethod
    def load(cls, filepath: Path) -> "WeightedLogisticBaseline":
        """Loads saved scaler and model."""
        data = joblib.load(filepath)
        instance = cls()
        if isinstance(data, dict):
            instance.scaler = data["scaler"]
            instance.model = data["model"]
        else:
            instance.model = data
        return instance


