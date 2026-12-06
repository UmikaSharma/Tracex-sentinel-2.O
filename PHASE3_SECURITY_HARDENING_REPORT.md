# TraceX Sentinel 2.0 — Phase 3: Security Hardening Report

**Date:** December 6, 2026  
**Scope:** Backend RBAC enforcement, removal of hardcoded default admin credentials, login brute-force & IP rate limiting, session/token audit, and audit log hygiene.  
**Preservation Guarantee:** `clean_supervised_trio_v4` model artifacts, thresholds (`0.3468` / `0.0888`), 20-feature schema, scoring logic, and frontend design remain unmodified.

---

## 1. Security Audit Findings & Remediations

| Area | Audit Finding | Remediation Implemented | Code Location |
| :--- | :--- | :--- | :--- |
| **RBAC Enforcement** | `deps.py` checked session validity only; `ANALYST` users could access `/auth/audit-logs` and `DELETE /transactions/{id}`. | Added reusable `require_roles(*allowed_roles)` dependency (`403 Forbidden` + `FORBIDDEN_ROLE_ACCESS` audit log). Applied `require_roles("ADMIN", "SUPER_ADMIN")` to `GET /auth/audit-logs` and `DELETE /transactions/{transaction_id}`. | [deps.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/api/deps.py#L62-L90), [auth.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/api/auth.py#L179), [transactions.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/api/transactions.py#L409) |
| **Hardcoded Admin Fallback** | `seed_initial_admin()` hardcoded `"AdminPassword123!"` when seeding `admin@tracex.sentinel`. | Removed hardcoded password completely. `seed_initial_admin()` now requires `ADMIN_INITIAL_PASSWORD` ($\ge 12$ chars, non-placeholder) from `.env` and skips seeding safely if unset. Removed `"AdminPassword123!"` from `tests/auth_helper.py`. | [auth_service.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/services/auth_service.py#L72-L106), [auth_helper.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/tests/auth_helper.py#L44-L49) |
| **Login Brute-Force & Rate Limiting** | `User.failed_login_attempts` and `User.locked_until` existed in DB schema but were never enforced in `login_credentials()`. | Implemented configurable per-account lockout (`LOGIN_MAX_FAILED_ATTEMPTS=5`, `LOGIN_LOCKOUT_MINUTES=15`) and per-IP 15-min sliding-window rate limiting (`LOGIN_RATE_LIMIT_MAX=20`), returning generic `401` / `429` responses. | [auth_service.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/services/auth_service.py#L108-L199) |
| **Session & Token Security** | Sessions use 256-bit `secrets.token_urlsafe(32)` stored as SHA-256 hashes with 2h/12h TTL, explicit logout revocation, and `401` auto-redirect in `frontend/src/api/client.ts`. | Verified intact and compatible with existing frontend; confirmed tokens are never logged. | [auth_service.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/services/auth_service.py#L720-L740) |
| **Audit Logging** | `SecurityAuditLog` records auth/OTP/RBAC/session events. | Verified `details` never contains passwords, OTPs, or session tokens; `GET /auth/audit-logs` now restricted to `ADMIN` / `SUPER_ADMIN`. | [auth_service.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/backend/services/auth_service.py#L40-L69) |

---

## 2. Automated Verification Summary
- New test suite: [test_phase3_security_hardening.py](file:///c:/Users/LOQ/OneDrive/Desktop/TraceX-Senitel/tests/test_phase3_security_hardening.py) (`6` tests covering RBAC `403`/`200`, hardcoded password removal, account lockout `429`, per-IP rate limit `429`, logout revocation `401`, and audit log hygiene).
- Executed alongside Phase 2 OTP tests, Phase 6 identity tests, `v4` promotion tests, live Clean Trio tests, and scoring API regression tests (exact pass/fail counts reported in final completion message).

---

## 3. Remaining Manual / Operational Checks
- Verify live browser login with an `ANALYST` account vs `ADMIN` account (confirming `/diagnostics` audit log API returns `403` for `ANALYST` and `200` for `ADMIN`).
- Ensure `ADMIN_INITIAL_PASSWORD` is only set during initial provisioning and rotated/removed afterward, and confirm `SMTP_*` credentials are configured in `.env` before production startup.
