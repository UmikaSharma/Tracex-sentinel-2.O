"""
Model development and evaluation package for TraceX-Sentinel 2.0.
"""

from src.models.baseline import RuleBasedSentinel, WeightedLogisticBaseline
from src.models.rf_model import RandomForestAMLClassifier
from src.models.xgb_model import XGBoostAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.catboost_model import CatBoostAMLClassifier
from src.models.isolation_forest_model import IsolationForestAMLClassifier
from src.models.ensemble import (
    SoftVotingAMLEnsemble,
    StackingAMLEnsemble,
    CalibratedAMLEnsemble
)
from src.models.evaluate import (
    evaluate_predictions,
    find_optimal_threshold,
    print_evaluation_summary,
    save_metrics_report
)

__all__ = [
    "RuleBasedSentinel",
    "WeightedLogisticBaseline",
    "RandomForestAMLClassifier",
    "XGBoostAMLClassifier",
    "LightGBMAMLClassifier",
    "CatBoostAMLClassifier",
    "IsolationForestAMLClassifier",
    "SoftVotingAMLEnsemble",
    "StackingAMLEnsemble",
    "CalibratedAMLEnsemble",
    "evaluate_predictions",
    "find_optimal_threshold",
    "print_evaluation_summary",
    "save_metrics_report"
]
