"""
Pydantic schemas for Real-Time AML Transaction Scoring.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator


class RiskFactor(BaseModel):
    """Specific feature contribution to AML risk score."""
    feature: str = Field(..., description="Feature identifier")
    contribution: float = Field(..., description="SHAP log-odds contribution")
    description: str = Field(..., description="Human-readable risk explanation")


class TransactionScoreRequest(BaseModel):
    """
    Input schema for POST /transactions/score.
    Strictly validates input without accepting ground-truth labels.
    """
    transaction_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique transaction ID",
        examples=["TXN-2024-SCORE-001"]
    )
    sender_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Sender account identifier",
        examples=["8000EBD30"]
    )
    receiver_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Receiver account identifier",
        examples=["8000F5340"]
    )
    amount: Decimal = Field(
        ...,
        gt=0,
        decimal_places=2,
        description="Amount paid (must be positive)",
        examples=[45000.00]
    )
    currency: str = Field(
        ...,
        min_length=3,
        max_length=10,
        description="Payment currency (e.g. US Dollar, Euro, Bitcoin)",
        examples=["US Dollar"]
    )
    timestamp: datetime = Field(
        ...,
        description="Transaction timestamp (ISO 8601)",
        examples=["2024-09-15T14:30:00+00:00"]
    )
    payment_type: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Payment format: ACH, Cheque, Credit Card, Cash, Reinvestment, Wire, Bitcoin",
        examples=["ACH"]
    )

    # Optional transaction dynamics
    from_bank: Optional[str] = Field(default="001", description="Originating bank code")
    to_bank: Optional[str] = Field(default="001", description="Receiving bank code")
    amount_received: Optional[Decimal] = Field(default=None, description="Amount in destination currency")
    receiving_currency: Optional[str] = Field(default=None, description="Destination currency")

    # Optional behavioral overrides if calculated externally
    sender_tx_count_24h: Optional[int] = Field(default=None, ge=0)
    sender_vol_sum_24h: Optional[float] = Field(default=None, ge=0.0)
    receiver_tx_count_24h: Optional[int] = Field(default=None, ge=0)
    receiver_vol_sum_24h: Optional[float] = Field(default=None, ge=0.0)
    sender_tx_count_72h: Optional[int] = Field(default=None, ge=0)
    sender_avg_amount_72h: Optional[float] = Field(default=None, ge=0.0)
    sender_entity_type: Optional[str] = Field(default=None, description="Corporation, Partnership, Sole Proprietorship")
    receiver_entity_type: Optional[str] = Field(default=None, description="Corporation, Partnership, Sole Proprietorship")

    @field_validator("timestamp", mode="before")
    @classmethod
    def ensure_utc_timestamp(cls, v: Any) -> datetime:
        if isinstance(v, str):
            import dateutil.parser
            dt = dateutil.parser.parse(v)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        if isinstance(v, datetime):
            if v.tzinfo is None:
                return v.replace(tzinfo=timezone.utc)
            return v.astimezone(timezone.utc)
        return v

    @field_validator("payment_type")
    @classmethod
    def clean_payment_type(cls, v: str) -> str:
        return v.strip()


class ConsensusMetrics(BaseModel):
    """Inter-model agreement and divergence metrics."""
    agreement_level: str = Field(..., description="STRONG_CONSENSUS, MODERATE_AGREEMENT, or DIVERGENT")
    divergence_score: float = Field(..., description="Standard deviation across supervised models")
    models_alerting: int = Field(..., description="Number of models exceeding their individual alert thresholds")
    total_models: int = Field(..., description="Total individual models evaluated")


class EnsembleScores(BaseModel):
    """Scores from all three trained ensemble architectures."""
    stacking: float = Field(..., description="5-Fold Stacking Ensemble risk score")
    soft_voting: float = Field(..., description="Soft Voting Ensemble risk score")
    calibrated: float = Field(..., description="Platt Calibrated Ensemble risk score")


class IndividualModelScores(BaseModel):
    """Scores from all individual supervised models."""
    random_forest: float = Field(..., description="Random Forest score")
    xgboost: float = Field(..., description="XGBoost score")
    lightgbm: float = Field(..., description="LightGBM champion score")
    catboost: float = Field(..., description="CatBoost score")
    logistic_regression: float = Field(..., description="Weighted Logistic Regression score")


class AnomalyDetectionResult(BaseModel):
    """Orthogonal unsupervised anomaly detection signal."""
    isolation_forest_anomaly_score: float = Field(..., description="Normalized Isolation Forest anomaly score [0, 1]")
    is_anomaly: bool = Field(..., description="True if anomaly score exceeds threshold")
    anomaly_status: str = Field(..., description="NORMAL, ELEVATED, or SEVERE_NOVEL_ANOMALY")


class TransactionScoreResponse(BaseModel):
    """
    Output schema for POST /transactions/score.
    Provides composite decision score, multi-model breakdown, ensemble comparison,
    and orthogonal anomaly detection.

    Governance Notice:
    risk_score represents the TraceX AML Risk Index (0 to 100, bounded in [0.0, 1.0]).
    It is a priority ranking index reflecting multi-model consensus suspicion,
    NOT an unadjusted Bayesian probability of criminal guilt.
    """
    transaction_id: str
    risk_score: float = Field(..., ge=0.0, le=1.0, description="TraceX AML Risk Index (0 to 100 scale represented in [0.0, 1.0])")
    risk_category: str = Field(..., description="LOW, MEDIUM, HIGH, or CRITICAL")
    alert_triggered: bool = Field(..., description="True if risk score meets or exceeds alert threshold")
    alert_id: Optional[str] = Field(default=None, description="Persisted PostgreSQL alert record ID")
    alert_threshold: float = Field(..., description="Current operating threshold")
    model_version: str = Field(default="clean_supervised_trio_v2", description="Model identifier")

    # Multi-model and ensemble breakdowns
    consensus: Optional[ConsensusMetrics] = Field(default=None, description="Inter-model agreement metrics")
    ensemble_scores: Optional[EnsembleScores] = Field(default=None, description="All ensemble architectures")
    individual_model_scores: Optional[IndividualModelScores] = Field(default=None, description="All supervised base models")
    anomaly_detection: Optional[AnomalyDetectionResult] = Field(default=None, description="Unsupervised anomaly detection")

    top_risk_factors: List[RiskFactor] = Field(default_factory=list, description="Top contributing factors via SHAP")
    limitations: List[str] = Field(default_factory=list, description="Explicit notes on feature computations / missing history")
    timestamp: datetime


class AlertResponse(BaseModel):
    """
    Schema for viewing persisted AML alerts.
    """
    alert_id: str
    transaction_id: str
    risk_score: float
    risk_category: str
    alert_triggered: bool
    reasons: Any
    timestamp: datetime
    review_status: str
    model_version: str

    class Config:
        from_attributes = True


class AlertStatusUpdate(BaseModel):
    """
    Schema for updating alert investigation status.
    """
    review_status: str = Field(
        ...,
        description="Updated status: PENDING, REVIEWED, ESCALATED, or DISMISSED",
        examples=["REVIEWED"]
    )



class InvestigationNoteCreate(BaseModel):
    """Input schema for creating a persistent analyst note."""
    content: str = Field(..., min_length=1, max_length=5000, description="Analyst note content")
    author: Optional[str] = Field(default="Compliance Officer", max_length=100, description="Note author")

    @field_validator("content")
    @classmethod
    def validate_content_not_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Note content cannot be empty or whitespace only.")
        return cleaned


class InvestigationNoteResponse(BaseModel):
    """Output schema for retrieving persistent analyst notes."""
    note_id: str
    alert_id: str
    transaction_id: str
    content: str
    created_at: datetime
    updated_at: datetime
    author: str

    class Config:
        from_attributes = True
