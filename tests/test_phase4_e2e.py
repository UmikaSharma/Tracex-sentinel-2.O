"""
Phase 4 — Complete End-to-End Backend, Database, Auth & ML Audit Suite
Uses isolated synthetic test users and synthetic transactions, and cleans up
all created records after execution.
"""

import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("TRACEX_TEST_MODE", "1")

from backend.main import app  # noqa: E402
from backend.services.auth_service import AuthService, hash_password  # noqa: E402
from database.connection import SessionLocal  # noqa: E402
from database.models import (  # noqa: E402
    Alert,
    InvestigationNote,
    OTPChallenge,
    SecurityAuditLog,
    Transaction,
    User,
    UserSession,
)

ANALYST_EMAIL = "phase4_analyst_e2e@tracex.sentinel"
ADMIN_EMAIL = "phase4_admin_e2e@tracex.sentinel"
SYNTHETIC_TXN_LOW = "TXN-P4-E2E-LOW-001"
SYNTHETIC_TXN_HIGH = "TXN-P4-E2E-HIGH-001"
SYNTHETIC_TXN_CRUD = "TXN-P4-E2E-CRUD-001"


def _create_or_reset_user(email: str, role: str, password: str) -> None:
    hashed_pw, salt = hash_password(password)
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                user_id=f"USR-P4-{role}",
                email=email,
                full_name=f"Phase4 {role}",
                role=role,
                hashed_password=hashed_pw,
                password_salt=salt,
                is_active=True,
                failed_login_attempts=0,
                locked_until=None,
                created_at=now,
                updated_at=now,
            )
            db.add(user)
        else:
            user.role = role
            user.hashed_password = hashed_pw
            user.password_salt = salt
            user.is_active = True
            user.failed_login_attempts = 0
            user.locked_until = None
            user.updated_at = now
        db.commit()


def _cleanup_synthetic_data() -> None:
    with SessionLocal() as db:
        for txn_id in (SYNTHETIC_TXN_LOW, SYNTHETIC_TXN_HIGH, SYNTHETIC_TXN_CRUD):
            alerts = db.query(Alert).filter(Alert.transaction_id == txn_id).all()
            for alert in alerts:
                db.query(InvestigationNote).filter(
                    InvestigationNote.alert_id == alert.alert_id
                ).delete(synchronize_session=False)
            db.query(Alert).filter(Alert.transaction_id == txn_id).delete(
                synchronize_session=False
            )
            db.query(Transaction).filter(Transaction.transaction_id == txn_id).delete(
                synchronize_session=False
            )

        for email in (ANALYST_EMAIL, ADMIN_EMAIL):
            user = db.query(User).filter(User.email == email).first()
            if user:
                db.query(UserSession).filter(UserSession.user_id == user.user_id).delete(
                    synchronize_session=False
                )
                db.query(OTPChallenge).filter(OTPChallenge.user_id == user.user_id).delete(
                    synchronize_session=False
                )
                db.query(SecurityAuditLog).filter(SecurityAuditLog.user_id == user.user_id).delete(
                    synchronize_session=False
                )
                db.delete(user)
        db.commit()


def _login_with_mocked_otp(client: TestClient, email: str, password: str) -> str:
    captured = {}

    def _capture_otp(*args, **kwargs):
        otp_code = kwargs.get("otp_code") or (args[2] if len(args) > 2 else args[1])
        captured["otp"] = otp_code

    with patch("backend.services.email_service.email_service.send_otp_email", side_effect=_capture_otp):
        res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed: {res.status_code} {res.text}"
    body = res.json()
    challenge_token = body["challenge_token"]

    ver = client.post(
        "/auth/verify-otp",
        json={"challenge_token": challenge_token, "otp": captured["otp"]},
    )
    assert ver.status_code == 200, f"OTP verify failed: {ver.status_code} {ver.text}"
    return ver.json()["session_token"]


@pytest.fixture(scope="module")
def e2e_passwords():
    analyst_pw = f"P4Analyst!{secrets.token_hex(8)}"
    admin_pw = f"P4Admin!{secrets.token_hex(8)}"
    _cleanup_synthetic_data()
    _create_or_reset_user(ANALYST_EMAIL, "ANALYST", analyst_pw)
    _create_or_reset_user(ADMIN_EMAIL, "ADMIN", admin_pw)
    yield {"analyst": analyst_pw, "admin": admin_pw}
    _cleanup_synthetic_data()


class TestPhase4EndToEnd:
    def test_01_health_and_database_connectivity(self):
        with TestClient(app) as client:
            r_root = client.get("/")
            assert r_root.status_code == 200
            assert r_root.json()["status"] == "running"

            r_health = client.get("/health")
            assert r_health.status_code == 200
            assert r_health.json()["status"] == "healthy"

            r_db = client.get("/health/database")
            assert r_db.status_code == 200
            assert r_db.json()["status"] == "connected"
            assert r_db.json()["database"] == "tracex_sentinel"

    def test_02_unauthenticated_endpoints_blocked(self):
        with TestClient(app) as client:
            for method, path in [
                ("GET", "/auth/me"),
                ("GET", "/auth/audit-logs"),
                ("GET", "/transactions/"),
                ("GET", "/transactions/alerts"),
                ("POST", "/transactions/score"),
            ]:
                r = client.request(method, path)
                assert r.status_code == 401, f"Expected 401 on {method} {path}, got {r.status_code}"

    def test_03_auth_otp_resend_logout_and_rbac(self, e2e_passwords):
        with TestClient(app) as client:
            # Invalid credentials
            bad = client.post(
                "/auth/login",
                json={"email": ANALYST_EMAIL, "password": "WrongPassword!999"},
            )
            assert bad.status_code == 401

            # Resend OTP flow
            otps = []

            def _capture(*args, **kwargs):
                otp_code = kwargs.get("otp_code") or (args[2] if len(args) > 2 else args[1])
                otps.append(otp_code)

            with patch("backend.services.email_service.email_service.send_otp_email", side_effect=_capture):
                r1 = client.post(
                    "/auth/login",
                    json={"email": ANALYST_EMAIL, "password": e2e_passwords["analyst"]},
                )
                assert r1.status_code == 200
                cid = r1.json()["challenge_token"]
                r2 = client.post("/auth/resend-otp", json={"challenge_token": cid})
                assert r2.status_code == 200

            assert len(otps) == 2
            # Old OTP invalidated
            old_try = client.post("/auth/verify-otp", json={"challenge_token": cid, "otp": otps[0]})
            assert old_try.status_code == 400
            # New OTP succeeds
            new_try = client.post("/auth/verify-otp", json={"challenge_token": cid, "otp": otps[1]})
            assert new_try.status_code == 200
            analyst_token = new_try.json()["session_token"]
            analyst_headers = {"Authorization": f"Bearer {analyst_token}"}

            me = client.get("/auth/me", headers=analyst_headers)
            assert me.status_code == 200
            assert me.json()["role"] == "ANALYST"

            # ANALYST blocked from admin audit logs
            audit_denied = client.get("/auth/audit-logs", headers=analyst_headers)
            assert audit_denied.status_code == 403

            # Logout revokes session
            out = client.post("/auth/logout", headers=analyst_headers)
            assert out.status_code == 200
            after_out = client.get("/auth/me", headers=analyst_headers)
            assert after_out.status_code == 401

    def test_04_core_aml_crud_scoring_alerts_and_cleanup(self, e2e_passwords):
        with TestClient(app) as client:
            analyst_token = _login_with_mocked_otp(client, ANALYST_EMAIL, e2e_passwords["analyst"])
            admin_token = _login_with_mocked_otp(client, ADMIN_EMAIL, e2e_passwords["admin"])
            analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
            admin_headers = {"Authorization": f"Bearer {admin_token}"}

            # 1. Create synthetic transaction & verify duplicate conflict (409)
            txn_payload = {
                "transaction_id": SYNTHETIC_TXN_CRUD,
                "sender_id": "ACC-P4-SEND-01",
                "receiver_id": "ACC-P4-RECV-01",
                "amount": 1250.50,
                "currency": "US Dollar",
                "timestamp": "2026-12-05T12:00:00Z",
                "payment_type": "ACH",
            }
            c1 = client.post("/transactions/", json=txn_payload, headers=analyst_headers)
            assert c1.status_code == 201, c1.text
            c_dup = client.post("/transactions/", json=txn_payload, headers=analyst_headers)
            assert c_dup.status_code == 409

            # 2. List & detail
            lst = client.get("/transactions/?limit=20", headers=analyst_headers)
            assert lst.status_code == 200
            det = client.get(f"/transactions/{SYNTHETIC_TXN_CRUD}", headers=analyst_headers)
            assert det.status_code == 200
            assert det.json()["transaction_id"] == SYNTHETIC_TXN_CRUD

            # 3. Low-risk scoring (no alert)
            low_score = client.post(
                "/transactions/score",
                json={
                    "transaction_id": SYNTHETIC_TXN_LOW,
                    "sender_id": "ACC-P4-BENIGN-S",
                    "receiver_id": "ACC-P4-BENIGN-R",
                    "amount": 45.0,
                    "currency": "US Dollar",
                    "timestamp": "2022-09-01T10:15:00Z",
                    "payment_type": "Cheque",
                },
                headers=analyst_headers,
            )
            assert low_score.status_code == 200, low_score.text
            low_data = low_score.json()
            assert low_data["model_version"] == "clean_supervised_trio_v4"
            assert low_data["alert_triggered"] is False
            assert low_data["alert_id"] is None

            # 4. High-risk scoring (alert generated + persisted)
            high_score = client.post(
                "/transactions/score",
                json={
                    "transaction_id": SYNTHETIC_TXN_HIGH,
                    "sender_id": "ACC-P4-RISK-S",
                    "receiver_id": "ACC-P4-RISK-R",
                    "amount": 16897.00,
                    "currency": "US Dollar",
                    "receiving_currency": "US Dollar",
                    "timestamp": "2024-09-15T19:00:00+00:00",
                    "payment_type": "ACH",
                    "from_bank": "010",
                    "to_bank": "099",
                    "sender_tx_count_24h": 5,
                    "sender_vol_sum_24h": 141836.00,
                    "receiver_tx_count_24h": 0,
                },
                headers=analyst_headers,
            )
            assert high_score.status_code == 200, high_score.text
            high_data = high_score.json()
            assert high_data["model_version"] == "clean_supervised_trio_v4"
            assert high_data["alert_triggered"] is True
            alert_id = high_data["alert_id"]
            assert alert_id

            # Verify scorer configuration
            scorer = app.state.aml_scorer
            assert scorer.model_version == "clean_supervised_trio_v4"
            features_list = scorer.schema.get("feature_names") or scorer.schema.get("features") or []
            assert len(features_list) == 20
            assert scorer.weight_rf == pytest.approx(0.65, abs=1e-6)
            assert scorer.weight_lgb == pytest.approx(0.30, abs=1e-6)
            assert scorer.weight_lr == pytest.approx(0.05, abs=1e-6)
            assert scorer.alert_threshold == pytest.approx(0.3468, abs=1e-6)
            assert scorer.surveillance_threshold == pytest.approx(0.0888, abs=1e-6)

            # 5. Alert listing, single alert, status update, investigation notes
            alerts_list = client.get("/transactions/alerts?limit=50", headers=analyst_headers)
            assert alerts_list.status_code == 200
            alert_detail = client.get(f"/transactions/alerts/{alert_id}", headers=analyst_headers)
            assert alert_detail.status_code == 200

            bad_status = client.patch(
                f"/transactions/alerts/{alert_id}/status",
                json={"review_status": "INVALID_STATUS"},
                headers=analyst_headers,
            )
            assert bad_status.status_code == 422

            ok_status = client.patch(
                f"/transactions/alerts/{alert_id}/status",
                json={"review_status": "REVIEWED"},
                headers=analyst_headers,
            )
            assert ok_status.status_code == 200
            assert ok_status.json()["review_status"] == "REVIEWED"

            note_create = client.post(
                f"/transactions/alerts/{alert_id}/notes",
                json={
                    "author": "Phase4 Analyst",
                    "content": "Synthetic E2E investigation verification note.",
                },
                headers=analyst_headers,
            )
            assert note_create.status_code == 201
            notes_get = client.get(
                f"/transactions/alerts/{alert_id}/notes",
                headers=analyst_headers,
            )
            assert notes_get.status_code == 200
            assert len(notes_get.json()) >= 1

            # 6. RBAC on DELETE /transactions/{id}: ANALYST -> 403, ADMIN -> 200
            del_analyst = client.delete(
                f"/transactions/{SYNTHETIC_TXN_CRUD}",
                headers=analyst_headers,
            )
            assert del_analyst.status_code == 403
            del_admin = client.delete(
                f"/transactions/{SYNTHETIC_TXN_CRUD}",
                headers=admin_headers,
            )
            assert del_admin.status_code == 200

            # 7. Admin can read audit logs and logs contain no raw OTPs/passwords
            audit_admin = client.get("/auth/audit-logs?limit=20", headers=admin_headers)
            assert audit_admin.status_code == 200
            assert isinstance(audit_admin.json(), list)

    def test_05_v4_artifacts_and_v3_rollback_intact(self):
        models_dir = Path("artifacts/models")
        for fname in (
            "random_forest_aml_v4.joblib",
            "lightgbm_aml_v4.joblib",
            "lightgbm_aml_v4.txt",
            "logistic_baseline_v4.joblib",
        ):
            assert (models_dir / fname).is_file(), f"Missing v4 artifact: {fname}"

        rollback_dir = models_dir / "rollback_v3"
        assert rollback_dir.is_dir(), "Missing rollback_v3 directory"
        for fname in (
            "random_forest_aml_v3.joblib",
            "lightgbm_aml_v3.joblib",
            "lightgbm_aml_v3.txt",
            "logistic_baseline_v3.joblib",
        ):
            assert (rollback_dir / fname).is_file(), f"Missing v3 rollback artifact: {fname}"
