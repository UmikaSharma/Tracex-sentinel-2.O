# TraceX Sentinel 2.0 — Release Readiness Checklist

**Target Release:** `clean_supervised_trio_v4` + Phase 2 OTP + Phase 3 Security Hardening  
**Assessment Date:** December 6, 2026

## 1. ML & Scoring Readiness
- [x] Active model verified as `clean_supervised_trio_v4`
- [x] 20-feature schema verified (`artifacts/features/feature_schema.json`)
- [x] Ensemble weights verified (`RF=0.65`, `LightGBM=0.30`, `LogisticRegression=0.05`)
- [x] Active thresholds verified (Priority `0.3468`, Surveillance `0.0888`)
- [x] All `v4` model artifacts and `artifacts/models/rollback_v3/` backups intact
- [x] Feature parity and scoring API regression tests passing (`36/36` + `5/5` + `6/6`)

## 2. Authentication, Security & RBAC Readiness
- [x] 2FA OTP email delivery fails closed when SMTP is unconfigured or errors (`6/6`)
- [x] Full 2FA session lifecycle verified (`12/12`)
- [x] Backend RBAC enforced (`ANALYST` blocked `403` on `/auth/audit-logs` and `DELETE /transactions/{id}`)
- [x] Hardcoded default admin password fallback removed (`ADMIN_INITIAL_PASSWORD` env var required)
- [x] Per-account lockout (`5` failures / `15` min) and per-IP rate limiting (`20` / `15` min) active
- [x] `.env` excluded in `.gitignore`; no secrets or raw OTPs in audit logs

## 3. Backend, Database & Build Readiness
- [x] PostgreSQL connectivity (`/health/database`) and schema integrity verified
- [x] Transaction CRUD, duplicate `409` guard, alert persistence, status updates, and investigation notes verified (`5/5` E2E + `6/6` Phase 5)
- [x] Frontend TypeScript check (`npm run typecheck`) passed
- [x] Frontend Vite production build (`npm run build`) passed

## 4. Pending Manual Verification (Required Before Final Sign-Off)
- [ ] Live Chrome browser walkthrough of Login, OTP, Forgot Password, Overview/Dashboard, Transactions, Alerts, Investigations, Diagnostics (`v4` ACTIVE), Monitoring, and Network pages (`http://127.0.0.1:5173`)
- [ ] Browser console & network tab inspection (0 uncaught JS errors, 0 unexpected 5xx/CORS errors)
- [ ] Role-based UI check (`ANALYST` vs `ADMIN`) and desktop/mobile responsive layout check
- [ ] Confirm `ADMIN_INITIAL_PASSWORD` is removed/rotated after initial admin provisioning and production `SMTP_*` variables are set in local `.env`
