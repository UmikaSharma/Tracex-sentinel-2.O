"""
Ensemble AML Model Implementations for TraceX-Sentinel 2.0.

Provides:
1. SoftVotingAMLEnsemble: Weighted probability combination of diverse classifiers.
2. StackingAMLEnsemble: Out-of-fold meta-learning stacking architecture.
3. CalibratedAMLEnsemble: Platt-calibrated probability ensemble for reliable risk scoring.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.calibration import CalibratedClassifierCV


class SoftVotingAMLEnsemble:
    """
    Soft Voting Ensemble combining predicted probabilities from multiple base models.
    Weights can be manually assigned or optimized on validation PR-AUC.
    """

    def __init__(
        self,
        base_models: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None
    ):
        self.base_models = base_models
        self.model_names = list(base_models.keys())
        
        if weights is None:
            # Default to equal weighting
            n = len(self.model_names)
            self.weights = {name: 1.0 / n for name in self.model_names}
        else:
            total_w = sum(weights.values())
            self.weights = {name: weights[name] / total_w for name in self.model_names}

    def fit(self, X_train: np.ndarray, y_train: np.ndarray, **kwargs):
        """Fits all base models that have not already been trained."""
        for name, model in self.base_models.items():
            if not hasattr(model, "model") or model.model is None:
                print(f"  [SoftVoting] Fitting base model: {name}...")
                model.fit(X_train, y_train)

    def optimize_weights_on_val(
        self,
        X_val: np.ndarray,
        y_val: np.ndarray,
        metric: str = "pr_auc"
    ):
        """
        Tunes voting weights on validation set using grid search over simplex.
        Zero test set exposure.
        """
        from sklearn.metrics import average_precision_score, f1_score
        
        # Precompute base predictions on validation set
        val_preds = {name: model.predict_proba(X_val) for name, model in self.base_models.items()}
        
        # Test candidate weight combinations
        names = self.model_names
        best_score = -1.0
        best_w = self.weights

        # Generate coarse grid over simplex
        grid_steps = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
        if len(names) == 3:
            for w0 in grid_steps:
                for w1 in grid_steps:
                    w2 = round(1.0 - w0 - w1, 4)
                    if w2 < 0.05:
                        continue
                    combined = w0 * val_preds[names[0]] + w1 * val_preds[names[1]] + w2 * val_preds[names[2]]
                    score = average_precision_score(y_val, combined)
                    if score > best_score:
                        best_score = score
                        best_w = {names[0]: w0, names[1]: w1, names[2]: w2}
        elif len(names) == 4:
            for w0 in [0.1, 0.2, 0.3, 0.4, 0.5]:
                for w1 in [0.1, 0.2, 0.3, 0.4]:
                    for w2 in [0.1, 0.2, 0.3]:
                        w3 = round(1.0 - w0 - w1 - w2, 4)
                        if w3 < 0.05:
                            continue
                        combined = (
                            w0 * val_preds[names[0]] +
                            w1 * val_preds[names[1]] +
                            w2 * val_preds[names[2]] +
                            w3 * val_preds[names[3]]
                        )
                        score = average_precision_score(y_val, combined)
                        if score > best_score:
                            best_score = score
                            best_w = {names[0]: w0, names[1]: w1, names[2]: w2, names[3]: w3}

        self.weights = best_w
        print(f"  [SoftVoting] Optimized validation weights: {self.weights} (Best Val PR-AUC: {best_score:.4f})")

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Computes weighted probability combination."""
        combined_prob = np.zeros(len(X), dtype=np.float32)
        for name, model in self.base_models.items():
            w = self.weights[name]
            combined_prob += w * model.predict_proba(X).astype(np.float32)
        return np.clip(combined_prob, 0.0, 1.0)

    def save(self, filepath: Path):
        """Persists ensemble artifact and model configuration."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "type": "SoftVotingAMLEnsemble",
            "base_models": self.base_models,
            "weights": self.weights,
            "model_names": self.model_names
        }
        joblib.dump(payload, filepath)
        print(f"Soft Voting Ensemble saved to: {filepath}")

    @classmethod
    def load(cls, filepath: Path) -> "SoftVotingAMLEnsemble":
        """Loads saved ensemble."""
        data = joblib.load(filepath)
        instance = cls(base_models=data["base_models"], weights=data["weights"])
        return instance


class StackingAMLEnsemble:
    """
    Two-stage Stacking Ensemble with out-of-fold meta-feature generation.
    Base models: Diverse supervised classifiers.
    Meta-model: Logistic Regression with balanced weighting.
    """

    def __init__(
        self,
        base_models: Dict[str, Any],
        n_splits: int = 5,
        random_state: int = 42
    ):
        self.base_models = base_models
        self.model_names = list(base_models.keys())
        self.n_splits = n_splits
        self.random_state = random_state
        self.meta_model = LogisticRegression(
            C=1.0,
            class_weight="balanced",
            max_iter=1000,
            random_state=self.random_state
        )
        self.is_fitted = False

    def fit_with_oof(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        base_constructors: Dict[str, Any]
    ):
        """
        Generates out-of-fold predictions on X_train using K-Fold cross validation,
        trains the meta-learner on OOF predictions, and trains final base models on full X_train.
        Zero test set exposure.
        """
        n_samples = len(X_train)
        n_models = len(self.model_names)
        oof_predictions = np.zeros((n_samples, n_models), dtype=np.float32)

        skf = StratifiedKFold(n_splits=self.n_splits, shuffle=True, random_state=self.random_state)
        print(f"  [Stacking] Generating Out-Of-Fold meta-features across {self.n_splits} folds...")

        for fold, (train_idx, val_idx) in enumerate(skf.split(X_train, y_train)):
            X_tr_f, y_tr_f = X_train[train_idx], y_train[train_idx]
            X_val_f, y_val_f = X_train[val_idx], y_train[val_idx]

            for m_idx, name in enumerate(self.model_names):
                # Instantiate fresh clone for fold training
                fold_model = base_constructors[name]()
                if name == "lightgbm":
                    from src.features.engineer import FEATURE_COLUMNS
                    fold_model.fit(X_tr_f, y_tr_f, X_val_f, y_val_f, FEATURE_COLUMNS)
                elif name in ("xgboost", "catboost"):
                    fold_model.fit(X_tr_f, y_tr_f, X_val_f, y_val_f)
                else:
                    fold_model.fit(X_tr_f, y_tr_f)

                oof_predictions[val_idx, m_idx] = fold_model.predict_proba(X_val_f)

        print(f"  [Stacking] OOF meta-matrix shape: {oof_predictions.shape}")

        # Train meta-learner on out-of-fold predictions
        print("  [Stacking] Fitting meta-model (Logistic Regression) on OOF predictions...")
        self.meta_model.fit(oof_predictions, y_train)

        # Train final base models on 100% of X_train
        print("  [Stacking] Fitting final base models on full training data...")
        for name, model in self.base_models.items():
            # If already fitted on full train, reuse; otherwise fit
            try:
                model.predict_proba(X_train[:5])
            except Exception:
                model.fit(X_train, y_train)

        self.is_fitted = True

    def get_meta_features(self, X: np.ndarray) -> np.ndarray:
        """Constructs meta-features matrix by predicting with all base models."""
        n_samples = len(X)
        meta_features = np.zeros((n_samples, len(self.model_names)), dtype=np.float32)
        for i, name in enumerate(self.model_names):
            meta_features[:, i] = self.base_models[name].predict_proba(X)
        return meta_features

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Generates predictions through two-stage stacking architecture."""
        meta_features = self.get_meta_features(X)
        return self.meta_model.predict_proba(meta_features)[:, 1]

    def save(self, filepath: Path):
        """Persists stacking ensemble and meta-learner."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "type": "StackingAMLEnsemble",
            "base_models": self.base_models,
            "meta_model": self.meta_model,
            "model_names": self.model_names,
            "n_splits": self.n_splits
        }
        joblib.dump(payload, filepath)
        print(f"Stacking Ensemble saved to: {filepath}")

    @classmethod
    def load(cls, filepath: Path) -> "StackingAMLEnsemble":
        """Loads saved stacking ensemble."""
        data = joblib.load(filepath)
        instance = cls(base_models=data["base_models"], n_splits=data.get("n_splits", 5))
        instance.meta_model = data["meta_model"]
        instance.is_fitted = True
        return instance


class CalibratedAMLEnsemble:
    """
    Ensemble over Platt-calibrated base model probabilities.
    Maps uncalibrated class-weighted raw scores to Bayesian posterior probabilities.
    """

    def __init__(
        self,
        base_models: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None
    ):
        self.base_models = base_models
        self.model_names = list(base_models.keys())
        self.calibrators: Dict[str, Any] = {}
        
        if weights is None:
            n = len(self.model_names)
            self.weights = {name: 1.0 / n for name in self.model_names}
        else:
            total_w = sum(weights.values())
            self.weights = {name: weights[name] / total_w for name in self.model_names}

    def fit_calibrators_on_val(self, X_val: np.ndarray, y_val: np.ndarray):
        """
        Fits Platt sigmoid calibrators strictly on validation predictions (zero test exposure).
        """
        print("  [CalibratedEnsemble] Fitting Platt sigmoid calibrators on validation data...")
        for name, model in self.base_models.items():
            raw_val = model.predict_proba(X_val).reshape(-1, 1)
            # Fit sigmoid calibrator: P(y=1 | raw_score)
            lr_cal = LogisticRegression(C=1.0, solver="lbfgs")
            lr_cal.fit(raw_val, y_val)
            self.calibrators[name] = lr_cal

    def predict_calibrated_proba(self, name: str, X: np.ndarray) -> np.ndarray:
        """Returns calibrated probability for an individual base model."""
        raw_prob = self.base_models[name].predict_proba(X).reshape(-1, 1)
        if name in self.calibrators:
            return self.calibrators[name].predict_proba(raw_prob)[:, 1]
        return raw_prob[:, 0]

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Computes weighted combination of calibrated probabilities."""
        combined_prob = np.zeros(len(X), dtype=np.float32)
        for name in self.model_names:
            w = self.weights[name]
            cal_prob = self.predict_calibrated_proba(name, X)
            combined_prob += w * cal_prob.astype(np.float32)
        return np.clip(combined_prob, 0.0, 1.0)

    def save(self, filepath: Path):
        """Persists calibrated ensemble artifact."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "type": "CalibratedAMLEnsemble",
            "base_models": self.base_models,
            "calibrators": self.calibrators,
            "weights": self.weights,
            "model_names": self.model_names
        }
        joblib.dump(payload, filepath)
        print(f"Calibrated Ensemble saved to: {filepath}")

    @classmethod
    def load(cls, filepath: Path) -> "CalibratedAMLEnsemble":
        """Loads saved calibrated ensemble."""
        data = joblib.load(filepath)
        instance = cls(base_models=data["base_models"], weights=data.get("weights"))
        instance.calibrators = data.get("calibrators", {})
        return instance
