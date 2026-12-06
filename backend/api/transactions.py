"""
Transaction CRUD and AML Real-Time Scoring routes.

Endpoints:
- POST   /transactions          → Create new transaction
- GET    /transactions          → List transactions with pagination
- POST   /transactions/score    → Real-time AML risk scoring using champion LightGBM
- GET    /transactions/alerts   → List generated AML alerts
- GET    /transactions/alerts/{alert_id}        → Get alert details
- PATCH  /transactions/alerts/{alert_id}/status → Update alert review status
- GET    /transactions/{id}     → Get single transaction by ID
- DELETE /transactions/{id}     → Delete single transaction
"""

import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import Alert, Transaction, InvestigationNote, User
from backend.api.deps import require_roles
from backend.schemas.transaction import (
    DeleteResponse,
    TransactionCreate,
    TransactionResponse,
)
from backend.schemas.scoring import (
    AlertResponse,
    AlertStatusUpdate,
    TransactionScoreRequest,
    TransactionScoreResponse,
    InvestigationNoteCreate,
    InvestigationNoteResponse,
)
from backend.services.aml_scorer import AMLScoringService

# APIRouter attached to main app
router = APIRouter(
    prefix="/transactions",
    tags=["Transactions"],
)

_global_scorer: Optional[AMLScoringService] = None


def get_scoring_service(request: Request) -> AMLScoringService:
    """
    Dependency returning the shared AMLScoringService instance.
    Prefers the instance stored in app.state during lifespan startup.
    Falls back to lazy singleton for standalone or test environments.
    """
    global _global_scorer
    scorer = getattr(request.app.state, "aml_scorer", None)
    if scorer is not None:
        return scorer

    if _global_scorer is None:
        try:
            _global_scorer = AMLScoringService()
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AML Scoring Service could not be initialized: {e}",
            )
    return _global_scorer


# ─────────────────────────────────────────────────────────────────────────────
# POST /transactions
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new transaction",
    description="Naya transaction insert karta hai PostgreSQL mein.",
)
def create_transaction(
    transaction_data: TransactionCreate,
    db: Session = Depends(get_db),
):
    """
    POST /transactions
    - Request body se data lega (Pydantic validate karega automatically).
    - Duplicate transaction_id pe 409 Conflict return karega.
    - Successfully insert hone pe 201 Created + transaction data return karega.
    """
    new_transaction = Transaction(
        transaction_id=transaction_data.transaction_id,
        sender_id=transaction_data.sender_id,
        receiver_id=transaction_data.receiver_id,
        amount=transaction_data.amount,
        currency=transaction_data.currency,
        timestamp=transaction_data.timestamp,
        payment_type=transaction_data.payment_type,
    )

    try:
        db.add(new_transaction)
        db.commit()
        db.refresh(new_transaction)
        return new_transaction

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transaction with ID '{transaction_data.transaction_id}' already exists.",
        )


# ─────────────────────────────────────────────────────────────────────────────
# GET /transactions
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/",
    response_model=List[TransactionResponse],
    status_code=status.HTTP_200_OK,
    summary="List all transactions",
    description="Saare transactions laata hai pagination ke saath.",
)
def list_transactions(
    skip: int = Query(default=0, ge=0, description="Kitne records skip karein (offset)"),
    limit: int = Query(default=10, ge=1, le=100, description="Ek baar mein kitne records laayein (max 100)"),
    db: Session = Depends(get_db),
):
    transactions = (
        db.query(Transaction)
        .order_by(Transaction.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return transactions


# ─────────────────────────────────────────────────────────────────────────────
# POST /transactions/score (AML Real-Time Scoring)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/score",
    response_model=TransactionScoreResponse,
    status_code=status.HTTP_200_OK,
    summary="Real-time AML Transaction Risk Scoring",
    description="Scores a transaction with the champion LightGBM model, provides SHAP risk explanations, and logs alerts to PostgreSQL.",
)
def score_transaction(
    score_request: TransactionScoreRequest,
    db: Session = Depends(get_db),
    scorer: AMLScoringService = Depends(get_scoring_service),
):
    """
    POST /transactions/score
    - Validates incoming transaction data.
    - Extracts 20-feature array strictly identical to training pipeline.
    - Generates probability risk score, category, and SHAP top risk factors.
    - If risk score >= threshold, persists alert record to PostgreSQL.
    """
    try:
        return scorer.score_transaction(score_request, db)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AML scoring failed: {str(e)}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# GET /transactions/alerts (AML Alerts List)
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/alerts",
    response_model=List[AlertResponse],
    status_code=status.HTTP_200_OK,
    summary="List generated AML alerts",
    description="Retrieve persisted AML alerts with filtering and pagination.",
)
def list_alerts(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    review_status: Optional[str] = Query(default=None, description="Filter by status: PENDING, REVIEWED, ESCALATED, DISMISSED"),
    db: Session = Depends(get_db),
):
    query = db.query(Alert)
    if review_status:
        query = query.filter(Alert.review_status == review_status.upper())
    alerts = query.order_by(Alert.timestamp.desc()).offset(skip).limit(limit).all()

    results = []
    for a in alerts:
        reasons_parsed = a.reasons
        try:
            reasons_parsed = json.loads(a.reasons)
        except Exception:
            pass
        results.append(AlertResponse(
            alert_id=a.alert_id,
            transaction_id=a.transaction_id,
            risk_score=a.risk_score,
            risk_category=a.risk_category,
            alert_triggered=a.alert_triggered,
            reasons=reasons_parsed,
            timestamp=a.timestamp,
            review_status=a.review_status,
            model_version=a.model_version,
        ))
    return results


# ─────────────────────────────────────────────────────────────────────────────
# GET /transactions/alerts/{alert_id} (Single Alert)
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/alerts/{alert_id}",
    response_model=AlertResponse,
    status_code=status.HTTP_200_OK,
    summary="Get single AML alert by ID",
)
def get_alert(alert_id: str, db: Session = Depends(get_db)):
    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )
    reasons_parsed = alert.reasons
    try:
        reasons_parsed = json.loads(alert.reasons)
    except Exception:
        pass
    return AlertResponse(
        alert_id=alert.alert_id,
        transaction_id=alert.transaction_id,
        risk_score=alert.risk_score,
        risk_category=alert.risk_category,
        alert_triggered=alert.alert_triggered,
        reasons=reasons_parsed,
        timestamp=alert.timestamp,
        review_status=alert.review_status,
        model_version=alert.model_version,
    )


# ─────────────────────────────────────────────────────────────────────────────
# PATCH /transactions/alerts/{alert_id}/status (Update Alert Status)
# ─────────────────────────────────────────────────────────────────────────────
@router.patch(
    "/alerts/{alert_id}/status",
    response_model=AlertResponse,
    status_code=status.HTTP_200_OK,
    summary="Update alert review status",
)
def update_alert_status(
    alert_id: str,
    update_data: AlertStatusUpdate,
    db: Session = Depends(get_db),
):
    valid_statuses = {"PENDING", "REVIEWED", "ESCALATED", "DISMISSED"}
    status_upper = update_data.review_status.upper()
    if status_upper not in valid_statuses:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid review_status. Must be one of: {', '.join(sorted(valid_statuses))}",
        )

    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )

    alert.review_status = status_upper
    db.commit()
    db.refresh(alert)

    reasons_parsed = alert.reasons
    try:
        reasons_parsed = json.loads(alert.reasons)
    except Exception:
        pass

    return AlertResponse(
        alert_id=alert.alert_id,
        transaction_id=alert.transaction_id,
        risk_score=alert.risk_score,
        risk_category=alert.risk_category,
        alert_triggered=alert.alert_triggered,
        reasons=reasons_parsed,
        timestamp=alert.timestamp,
        review_status=alert.review_status,
        model_version=alert.model_version,
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /transactions/alerts/{alert_id}/notes (Add Investigation Note)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/alerts/{alert_id}/notes",
    response_model=InvestigationNoteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an analyst note to an alert / investigation",
)
def create_investigation_note(
    alert_id: str,
    note_data: InvestigationNoteCreate,
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )

    now = datetime.now(timezone.utc)
    note_id = f"NOTE-{uuid.uuid4().hex[:12].upper()}"

    new_note = InvestigationNote(
        note_id=note_id,
        alert_id=alert.alert_id,
        transaction_id=alert.transaction_id,
        content=note_data.content,
        created_at=now,
        updated_at=now,
        author=note_data.author or "Compliance Officer",
    )
    db.add(new_note)
    db.commit()
    db.refresh(new_note)
    return new_note


# ─────────────────────────────────────────────────────────────────────────────
# GET /transactions/alerts/{alert_id}/notes (List Investigation Notes)
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/alerts/{alert_id}/notes",
    response_model=List[InvestigationNoteResponse],
    status_code=status.HTTP_200_OK,
    summary="Get all analyst notes for an alert / investigation",
)
def list_investigation_notes(
    alert_id: str,
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert '{alert_id}' not found.",
        )

    notes = (
        db.query(InvestigationNote)
        .filter(InvestigationNote.alert_id == alert_id)
        .order_by(InvestigationNote.created_at.desc())
        .all()
    )
    return notes


# ─────────────────────────────────────────────────────────────────────────────
# GET /transactions/{transaction_id}
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/{transaction_id}",
    response_model=TransactionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a single transaction",
    description="Ek specific transaction ID se dhundta hai.",
)
def get_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
):
    transaction = db.query(Transaction).filter(
        Transaction.transaction_id == transaction_id
    ).first()

    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found.",
        )

    return transaction


# ─────────────────────────────────────────────────────────────────────────────
# DELETE /transactions/{transaction_id}
# ─────────────────────────────────────────────────────────────────────────────
@router.delete(
    "/{transaction_id}",
    response_model=DeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a transaction",
    description="Transaction ko ID se permanently delete karta hai.",
)
def delete_transaction(
    transaction_id: str,
    current_user: User = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    transaction = db.query(Transaction).filter(
        Transaction.transaction_id == transaction_id
    ).first()

    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found.",
        )

    db.delete(transaction)
    db.commit()

    return DeleteResponse(
        message="Transaction deleted successfully.",
        transaction_id=transaction_id,
    )
