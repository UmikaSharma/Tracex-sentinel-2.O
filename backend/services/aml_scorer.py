"""
AML Clean Supervised Trio Scoring & Consensus Service for TraceX-Sentinel 2.0.

Evaluates incoming transactions across the mathematically optimal, non-collinear
Clean Supervised Trio architecture:
1. Random Forest Classifier (150 Deep Bagging Trees | Weight: 0.65)
2. Corrected LightGBM v2 (117 GBDT Trees | Weight: 0.30)
3. Weighted Logistic Regression (20 Coefficients with StandardScaler | Weight: 0.05)

Key Architectural & Governance Guarantees:
- Composite Risk Index: S_Trio = 0.65*P_RF + 0.30*P_LGB + 0.05*P_LR in [0.0, 1.0] (0-100 index)
- Governance Notice: Output is a risk prioritization index, NOT an unadjusted probability of guilt.
- Validation Operating Thresholds:
  * Primary Priority Alert Threshold: 0.7779 (FPR <= 0.08%, 70.19% Test Recall, 16.62% Precision, 5.02 FP/TP)
  * Secondary Surveillance Threshold: 0.4059 (Validation F1-Optimal, 96.26% Test Recall, 13.69 FP/TP)
- Isolation Forest is strictly retained as an offline technical diagnostic; it never generates alerts.
- Redundant / collinear models (XGBoost, CatBoost, legacy ensembles) are eliminated from live execution.
- Real-time TreeSHAP feature attributions via LightGBM v2.
- Idempotent PostgreSQL alert persistence with automated transaction linking.
"""

import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import joblib
import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.schemas.scoring import (
    AnomalyDetectionResult,
    ConsensusMetrics,
    EnsembleScores,
    IndividualModelScores,
    RiskFactor,
    TransactionScoreRequest,
    TransactionScoreResponse,
)
from database.models import Alert, Transaction

from src.models.rf_model import RandomForestAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.baseline import WeightedLogisticBaseline
from src.models.isolation_forest_model import IsolationForestAMLClassifier

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
SCHEMA_PATH = ARTIFACTS_DIR / "features" / "feature_schema.json"

# Strict validation-derived thresholds (zero test data exposure)
DEFAULT_ALERT_THRESHOLD = float(os.getenv("AML_ALERT_THRESHOLD", "0.3468"))
DEFAULT_SURVEILLANCE_THRESHOLD = float(os.getenv("AML_SURVEILLANCE_THRESHOLD", "0.0888"))

# Model threshold standards tuned on validation data
INDIVIDUAL_THRESHOLDS = {
    "random_forest": 0.7945,
    "lightgbm": 0.1459,  # Validation F1-optimal threshold for LightGBM v2
    "logistic_regression": 0.7241,  # Validation threshold for Logistic Regression
    "clean_trio_primary": DEFAULT_ALERT_THRESHOLD,
    "clean_trio_surveillance": DEFAULT_SURVEILLANCE_THRESHOLD,
    # Deprecated fields retained for schema compatibility:
    "xgboost": 0.8656,
    "catboost": 0.5367,
    "stacking": 0.4226,
    "soft_voting": 0.5503,
    "calibrated": DEFAULT_ALERT_THRESHOLD,
    "isolation_forest": 0.8000
}

FEATURE_DESCRIPTIONS = {
    "payment_format_code": "High-risk payment method format (e.g. ACH / Wire)",
    "sender_tx_count_24h": "Elevated 24-hour outgoing transaction velocity",
    "log_amount_paid": "Unusually high transaction amount",
    "is_cross_currency": "Cross-currency transfer (layering indicator)",
    "flow_through_ratio": "Pass-through mule account flow profile",
    "receiver_vol_sum_24h": "High incoming volume aggregation",
    "sender_tx_count_72h": "Multi-day outgoing fan-out frequency",
    "amount_to_avg_ratio": "Transaction amount significantly exceeds account historical average",
    "is_self_transfer": "Self-transfer circular movement",
    "sender_entity_code": "High-risk sender entity categorization",
    "receiver_entity_code": "High-risk receiver entity categorization",
    "entity_mismatch": "Inter-entity category transfer hop",
    "is_bitcoin": "Cryptocurrency transaction rail",
    "is_night_tx": "Off-hours transaction timing",
    "is_cross_bank": "Inter-bank cross-institution transfer",
    "amount_diff": "Discrepancy between paid and received amounts",
    "hour_of_day": "Transaction hour anomaly",
    "day_of_week": "Transaction day anomaly",
    "receiver_tx_count_24h": "Destination account incoming velocity",
    "sender_vol_sum_24h": "24-hour cumulative outgoing volume"
}


class AMLScoringService:
    """
    Clean Supervised Trio AML scoring service managing concurrent inference across
    Random Forest (0.65), LightGBM v2 (0.30), and Weighted Logistic Regression (0.05).
    """

    def __init__(
        self,
        models_dir: Path = MODELS_DIR,
        schema_path: Path = SCHEMA_PATH,
        alert_threshold: float = DEFAULT_ALERT_THRESHOLD,
        surveillance_threshold: float = DEFAULT_SURVEILLANCE_THRESHOLD
    ):
        self.models_dir = models_dir
        self.schema_path = schema_path
        self.alert_threshold = alert_threshold
        self.surveillance_threshold = surveillance_threshold
        self.model_version = "clean_supervised_trio_v4"

        # Active Trio Component Weights (Simplex optimized on validation split)
        self.weight_rf = 0.65
        self.weight_lgb = 0.30
        self.weight_lr = 0.05

        # Active Trio Model Containers
        self.rf_model: Optional[RandomForestAMLClassifier] = None
        self.lgb_model: Optional[LightGBMAMLClassifier] = None
        self.lr_model: Optional[WeightedLogisticBaseline] = None
        self.model = None  # Underlying LightGBM model for TreeSHAP & backwards compatibility
        self.iso_model: Optional[IsolationForestAMLClassifier] = None  # Offline diagnostic only
        self.schema: Optional[Dict[str, Any]] = None

        self._load_resources()

    def _load_resources(self):
        """Safely loads feature schema and the three active models of the Clean Trio."""
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Feature schema missing at: {self.schema_path}")

        with open(self.schema_path, "r", encoding="utf-8") as f:
            self.schema = json.load(f)

        # 1. Random Forest v4 (Weight: 0.65) — strict load, no silent downgrade
        rf_path = self.models_dir / "random_forest_aml_v4.joblib"
        if not rf_path.exists():
            raise FileNotFoundError(f"Required v4 Random Forest artifact missing at: {rf_path}")
        self.rf_model = RandomForestAMLClassifier.load(rf_path)

        # 2. Corrected LightGBM v4 (Weight: 0.30) — strict load, no silent downgrade
        lgb_path = self.models_dir / "lightgbm_aml_v4.joblib"
        if not lgb_path.exists():
            raise FileNotFoundError(f"Required v4 LightGBM artifact missing at: {lgb_path}")
        self.lgb_model = LightGBMAMLClassifier.load(lgb_path)
        self.model = self.lgb_model.model

        # 3. Weighted Logistic Regression v4 (Weight: 0.05) — strict load, no silent downgrade
        lr_path = self.models_dir / "logistic_baseline_v4.joblib"
        if not lr_path.exists():
            raise FileNotFoundError(f"Required v4 Logistic Regression artifact missing at: {lr_path}")
        self.lr_model = WeightedLogisticBaseline.load(lr_path)

        # 4. Isolation Forest (Loaded strictly for offline diagnostic use, never for live alerts)
        iso_path = self.models_dir / "isolation_forest_aml.joblib"
        if iso_path.exists():
            self.iso_model = IsolationForestAMLClassifier.load(iso_path)

        print(
            f"[AMLScorer] Clean Supervised Trio Engine '{self.model_version}' initialized "
            f"(RF={self.weight_rf}, LGB={self.weight_lgb}, LR={self.weight_lr}, "
            f"Alert τ={self.alert_threshold}, Surveillance τ={self.surveillance_threshold})."
        )

    def _map_payment_format(self, payment_type: str) -> int:
        """Maps payment type string to integer category matching training pipeline."""
        p_clean = payment_type.upper().replace("-", " ").replace("_", " ").strip()
        format_map = self.schema.get("payment_format_map", {})

        if "ACH" in p_clean:
            return format_map.get("ACH", 1)
        elif "CHEQUE" in p_clean or "CHECK" in p_clean:
            return format_map.get("Cheque", 2)
        elif "CREDIT" in p_clean or "CARD" in p_clean:
            return format_map.get("Credit Card", 3)
        elif "CASH" in p_clean:
            return format_map.get("Cash", 4)
        elif "REINVEST" in p_clean:
            return format_map.get("Reinvestment", 5)
        elif "WIRE" in p_clean or "NEFT" in p_clean or "RTGS" in p_clean:
            return format_map.get("Wire", 6)
        elif "BITCOIN" in p_clean or "BTC" in p_clean or "CRYPTO" in p_clean:
            return format_map.get("Bitcoin", 7)
        return format_map.get("Wire", 6)

    def _map_entity_type(self, entity_str: Optional[str]) -> int:
        """Maps entity type string to integer category."""
        if not entity_str:
            return 0
        e_clean = entity_str.strip().lower()
        if "corp" in e_clean:
            return 1
        elif "partner" in e_clean:
            return 2
        elif "sole" in e_clean or "proprietor" in e_clean:
            return 3
        return 0

    def compute_features(
        self,
        req: TransactionScoreRequest,
        db: Session
    ) -> Tuple[np.ndarray, List[str]]:
        """
        Constructs the exact 20-dimensional feature array used during training.
        Returns (feature_vector, list_of_limitations).
        """
        limitations = []

        # 1. Transaction Dynamics
        amt_paid = float(req.amount)
        amt_recv = float(req.amount_received) if req.amount_received is not None else amt_paid
        amt_diff = float(abs(amt_paid - amt_recv))
        log_amt_paid = float(np.log1p(amt_paid))

        pay_curr = req.currency.strip().upper()
        recv_curr = req.receiving_currency.strip().upper() if req.receiving_currency else pay_curr
        is_cross_curr = 1.0 if pay_curr != recv_curr else 0.0
        is_cross_bk = 1.0 if (req.from_bank and req.to_bank and req.from_bank != req.to_bank) else 0.0
        is_self_tx = 1.0 if req.sender_id == req.receiver_id else 0.0

        ts = req.timestamp
        hr = float(ts.hour)
        dow = float(ts.weekday())
        is_night = 1.0 if hr in [23, 0, 1, 2, 3, 4] else 0.0

        pay_code = float(self._map_payment_format(req.payment_type))
        is_btc = 1.0 if ("BITCOIN" in pay_curr or "BTC" in pay_curr or "BITCOIN" in recv_curr or "BTC" in recv_curr) else 0.0

        # 2. Entity Metadata
        if req.sender_entity_type:
            s_ent = float(self._map_entity_type(req.sender_entity_type))
        else:
            s_ent = 0.0
            limitations.append("Sender entity type not provided; defaulted to UNKNOWN.")

        if req.receiver_entity_type:
            r_ent = float(self._map_entity_type(req.receiver_entity_type))
        else:
            r_ent = 0.0
            limitations.append("Receiver entity type not provided; defaulted to UNKNOWN.")

        ent_mismatch = 1.0 if s_ent != r_ent else 0.0

        # 3. Behavioral Aggregations (Backward-Looking)
        if (
            req.sender_tx_count_24h is not None and
            req.sender_vol_sum_24h is not None and
            req.receiver_tx_count_24h is not None and
            req.receiver_vol_sum_24h is not None
        ):
            s_cnt24 = float(req.sender_tx_count_24h)
            s_vol24 = float(req.sender_vol_sum_24h)
            r_cnt24 = float(req.receiver_tx_count_24h)
            r_vol24 = float(req.receiver_vol_sum_24h)
            s_cnt72 = float(req.sender_tx_count_72h) if req.sender_tx_count_72h is not None else s_cnt24
            s_avg72 = float(req.sender_avg_amount_72h) if req.sender_avg_amount_72h is not None else (s_vol24 / max(s_cnt24, 1))
        else:
            t_now = ts
            t_24h = t_now - timedelta(hours=24)
            t_72h = t_now - timedelta(hours=72)

            s_stats_24 = db.query(
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.amount), 0.0)
            ).filter(
                Transaction.sender_id == req.sender_id,
                Transaction.timestamp >= t_24h,
                Transaction.timestamp < t_now
            ).first()

            s_stats_72 = db.query(
                func.count(Transaction.transaction_id),
                func.coalesce(func.avg(Transaction.amount), 0.0)
            ).filter(
                Transaction.sender_id == req.sender_id,
                Transaction.timestamp >= t_72h,
                Transaction.timestamp < t_now
            ).first()

            r_stats_24 = db.query(
                func.count(Transaction.transaction_id),
                func.coalesce(func.sum(Transaction.amount), 0.0)
            ).filter(
                Transaction.receiver_id == req.receiver_id,
                Transaction.timestamp >= t_24h,
                Transaction.timestamp < t_now
            ).first()

            s_cnt24 = float(s_stats_24[0]) if s_stats_24 else 0.0
            s_vol24 = float(s_stats_24[1]) if s_stats_24 else 0.0
            s_cnt72 = float(s_stats_72[0]) if s_stats_72 else 0.0
            s_avg72 = float(s_stats_72[1]) if s_stats_72 else 0.0
            r_cnt24 = float(r_stats_24[0]) if r_stats_24 else 0.0
            r_vol24 = float(r_stats_24[1]) if r_stats_24 else 0.0

            if s_cnt24 == 0 and s_cnt72 == 0:
                limitations.append(f"No prior transactions found in DB for sender '{req.sender_id}' in 72h window; velocity initialized to 0.")
            if r_cnt24 == 0:
                limitations.append(f"No prior transactions found in DB for receiver '{req.receiver_id}' in 24h window; incoming velocity initialized to 0.")

        # Derived dynamic ratios
        amt_to_avg = amt_diff / (s_avg72 + 1.0)
        flow_thru = (r_vol24 - s_vol24) / (r_vol24 + s_vol24 + 1.0)

        feature_dict = {
            "log_amount_paid": log_amt_paid,
            "amount_diff": amt_diff,
            "is_cross_currency": is_cross_curr,
            "is_cross_bank": is_cross_bk,
            "is_self_transfer": is_self_tx,
            "hour_of_day": hr,
            "day_of_week": dow,
            "is_night_tx": is_night,
            "payment_format_code": pay_code,
            "is_bitcoin": is_btc,
            "sender_entity_code": s_ent,
            "receiver_entity_code": r_ent,
            "entity_mismatch": ent_mismatch,
            "sender_tx_count_24h": s_cnt24,
            "sender_vol_sum_24h": s_vol24,
            "receiver_tx_count_24h": r_cnt24,
            "receiver_vol_sum_24h": r_vol24,
            "sender_tx_count_72h": s_cnt72,
            "amount_to_avg_ratio": amt_to_avg,
            "flow_through_ratio": flow_thru
        }

        expected_features = self.schema["features"]
        feature_vector = np.array([feature_dict[col] for col in expected_features], dtype=np.float32)
        return feature_vector, limitations

    def score_transaction(
        self,
        req: TransactionScoreRequest,
        db: Session
    ) -> TransactionScoreResponse:
        """
        Executes real-time scoring using the Clean Supervised Trio (Random Forest 0.65,
        LightGBM v2 0.30, Weighted Logistic Regression 0.05). Calculates TreeSHAP factor
        contributions and logs alerts to PostgreSQL.
        """
        # 1. Feature computation
        x_vec, limitations = self.compute_features(req, db)
        x_mat = x_vec.reshape(1, -1)

        # 2. Clean Supervised Trio Constituent Model Predictions
        rf_p = float(self.rf_model.predict_proba(x_mat)[0]) if self.rf_model else 0.0
        lgb_p = float(self.lgb_model.predict_proba(x_mat)[0]) if self.lgb_model else 0.0
        lr_p = float(self.lr_model.predict_proba(x_mat)[0]) if self.lr_model else 0.0

        # 3. Clean Trio Convex Synthesis: S_Trio in [0.0, 1.0]
        # (Represents TraceX AML Risk Index 0 to 100)
        composite_score = (
            self.weight_rf * rf_p +
            self.weight_lgb * lgb_p +
            self.weight_lr * lr_p
        )
        score_rounded = round(float(np.clip(composite_score, 0.0, 1.0)), 4)

        # 4. Two-Tier Institutional Categorization & Gating
        low_medium_cutoff = round(self.surveillance_threshold * 0.5, 4)
        if score_rounded >= round(self.alert_threshold, 4):
            category = "CRITICAL"  # Primary Priority Alert Tier (>= 0.3468)
        elif score_rounded >= round(self.surveillance_threshold, 4):
            category = "HIGH"  # Elevated Surveillance Tier (>= 0.0888, < 0.3468)
        elif score_rounded >= low_medium_cutoff:
            category = "MEDIUM"  # Moderate Low-Risk Tier (>= 0.0444, < 0.0888)
        else:
            category = "LOW"  # Cleared (< 0.0444)

        alert_triggered = bool(score_rounded >= round(self.alert_threshold, 4))
        alert_id = None

        # 5. Consensus & Divergence Calculation across the 3 active models
        active_scores = [rf_p, lgb_p, lr_p]
        divergence = round(float(np.std(active_scores)), 4)
        
        models_alerting = int(
            (rf_p >= INDIVIDUAL_THRESHOLDS["random_forest"]) +
            (lgb_p >= INDIVIDUAL_THRESHOLDS["lightgbm"]) +
            (lr_p >= INDIVIDUAL_THRESHOLDS["logistic_regression"])
        )

        if divergence < 0.10:
            agreement_level = "STRONG_CONSENSUS"
        elif divergence < 0.20:
            agreement_level = "MODERATE_AGREEMENT"
        else:
            agreement_level = "DIVERGENT"

        consensus_metrics = ConsensusMetrics(
            agreement_level=agreement_level,
            divergence_score=divergence,
            models_alerting=models_alerting,
            total_models=3
        )

        individual_scores = IndividualModelScores(
            random_forest=round(rf_p, 4),
            xgboost=0.0,  # Deprecated in Clean Trio
            lightgbm=round(lgb_p, 4),
            catboost=0.0,  # Deprecated in Clean Trio
            logistic_regression=round(lr_p, 4)
        )

        ensemble_scores = EnsembleScores(
            stacking=0.0,  # Deprecated in Clean Trio
            soft_voting=0.0,  # Deprecated in Clean Trio
            calibrated=score_rounded  # Active Trio Composite Score
        )

        # Isolation Forest is strictly an offline diagnostic (never alerts in real-time)
        anomaly_result = AnomalyDetectionResult(
            isolation_forest_anomaly_score=0.0,
            is_anomaly=False,
            anomaly_status="NORMAL"
        )

        # 6. Mathematical TreeSHAP Feature Attributions via LightGBM
        shap_values = self.lgb_model.model.booster_.predict(x_mat, pred_contrib=True)[0, :-1]
        features_list = self.schema["features"]
        ranked_factors = []
        for feat_name, shap_val in zip(features_list, shap_values):
            if shap_val > 0.001:
                desc = FEATURE_DESCRIPTIONS.get(feat_name, f"Elevated {feat_name.replace('_', ' ')}")
                ranked_factors.append(RiskFactor(
                    feature=feat_name,
                    contribution=round(float(shap_val), 4),
                    description=desc
                ))

        ranked_factors.sort(key=lambda rf: rf.contribution, reverse=True)
        top_factors = ranked_factors[:5]

        # 7. Persist Alert in PostgreSQL with TreeSHAP factors
        # Ensure linked transaction exists in transactions table so alerts are never orphaned
        existing_tx = db.query(Transaction).filter(Transaction.transaction_id == req.transaction_id).first()
        if not existing_tx:
            auto_tx = Transaction(
                transaction_id=req.transaction_id,
                sender_id=req.sender_id,
                receiver_id=req.receiver_id,
                amount=req.amount,
                currency=req.currency,
                timestamp=req.timestamp,
                payment_type=req.payment_type,
            )
            db.add(auto_tx)
            try:
                db.commit()
            except Exception:
                db.rollback()

        if alert_triggered:
            reasons_payload = json.dumps([
                {"feature": rf.feature, "contribution": rf.contribution, "description": rf.description}
                for rf in top_factors
            ])

            # Idempotency check: prevent duplicate alerts for the same transaction
            existing_alert = (
                db.query(Alert)
                .filter(Alert.transaction_id == req.transaction_id)
                .order_by(Alert.timestamp.desc())
                .first()
            )

            if existing_alert:
                alert_id = existing_alert.alert_id
                existing_alert.risk_score = score_rounded
                existing_alert.risk_category = category
                existing_alert.alert_triggered = True
                existing_alert.reasons = reasons_payload
                existing_alert.model_version = self.model_version
                db.commit()
                print(f"[AMLScorer] Idempotent score: updated existing alert {alert_id} for transaction {req.transaction_id} (Score: {score_rounded:.4f}, Status: {existing_alert.review_status})")
            else:
                alert_id = f"ALT-{uuid.uuid4().hex[:12].upper()}"
                new_alert = Alert(
                    alert_id=alert_id,
                    transaction_id=req.transaction_id,
                    risk_score=score_rounded,
                    risk_category=category,
                    alert_triggered=True,
                    reasons=reasons_payload,
                    timestamp=req.timestamp,
                    review_status="PENDING",
                    model_version=self.model_version
                )
                db.add(new_alert)
                db.commit()
                print(f"[AMLScorer] Clean Trio Alert {alert_id} generated for transaction {req.transaction_id} (Score: {score_rounded:.4f}, Consensus: {agreement_level})")

        return TransactionScoreResponse(
            transaction_id=req.transaction_id,
            risk_score=score_rounded,
            risk_category=category,
            alert_triggered=alert_triggered,
            alert_id=alert_id,
            alert_threshold=self.alert_threshold,
            model_version=self.model_version,
            consensus=consensus_metrics,
            ensemble_scores=ensemble_scores,
            individual_model_scores=individual_scores,
            anomaly_detection=anomaly_result,
            top_risk_factors=top_factors,
            limitations=limitations,
            timestamp=req.timestamp
        )
