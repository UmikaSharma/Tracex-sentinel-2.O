"""
Phase 7 Safe Database Migration:
1. Adds account lockout columns to 'users': failed_login_attempts, locked_until.
2. Adds cryptographic hash chaining columns to 'security_audit_logs': previous_hash, entry_hash, request_id.
3. Backfills hash chain for existing audit logs.
4. Seeds provisioned role test accounts: SUPER_ADMIN, ADMIN, ANALYST.
"""

import hashlib
import json
from pathlib import Path
import sys
from sqlalchemy import text

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from database.connection import engine, SessionLocal
from database.models import User, SecurityAuditLog
from backend.services.crypto import hash_password


def run_migration():
    print("Running Phase 7 Safe Database Migration...")
    
    with engine.begin() as conn:
        # 1. Update users table
        conn.execute(text("""
            ALTER TABLE users 
            ADD COLUMN IF NOT EXISTS failed_login_attempts INTEGER DEFAULT 0 NOT NULL,
            ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ NULL;
        """))
        print("  -> Checked/added 'failed_login_attempts' and 'locked_until' to users table.")

        # 2. Update security_audit_logs table
        conn.execute(text("""
            ALTER TABLE security_audit_logs 
            ADD COLUMN IF NOT EXISTS previous_hash VARCHAR(64) NULL,
            ADD COLUMN IF NOT EXISTS entry_hash VARCHAR(64) NULL,
            ADD COLUMN IF NOT EXISTS request_id VARCHAR(100) NULL;
        """))
        print("  -> Checked/added 'previous_hash', 'entry_hash', 'request_id' to security_audit_logs table.")

    # 3. Backfill hash chain for existing audit logs if any are null
    db = SessionLocal()
    try:
        logs = db.query(SecurityAuditLog).order_by(SecurityAuditLog.timestamp.asc()).all()
        prev_hash = hashlib.sha256(b"GENESIS_TRACEX_SENTINEL_2_0_AUDIT_LOG_CHAIN").hexdigest()
        updated_count = 0
        for log in logs:
            if not log.entry_hash:
                log.previous_hash = prev_hash
                content = f"{log.log_id}|{log.timestamp.isoformat()}|{log.event_type}|{log.user_id}|{log.status}|{log.previous_hash}"
                log.entry_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
                updated_count += 1
            prev_hash = log.entry_hash
        
        if updated_count > 0:
            db.commit()
            print(f"  -> Backfilled cryptographic hash chain for {updated_count} existing audit log records.")
        else:
            print("  -> Cryptographic hash chain already up to date.")

        # 4. Seed users for each RBAC role if missing
        role_accounts = [
            ("superadmin@tracex.sentinel", "SuperAdmin@2026!", "Chief Compliance & Security Officer", "SUPER_ADMIN"),
            ("admin@tracex.sentinel", "AdminSecure@2026!", "Sentinel Lead Operations Administrator", "ADMIN"),
            ("analyst@tracex.sentinel", "AnalystSecure@2026!", "Financial Crime Senior Analyst", "ANALYST")
        ]

        for email, pwd, name, role in role_accounts:
            existing = db.query(User).filter(User.email == email).first()
            if not existing:
                h_pwd, salt = hash_password(pwd)
                new_u = User(
                    user_id=f"USR-{role[:3]}-{email.split('@')[0].upper()}",
                    email=email,
                    hashed_password=h_pwd,
                    password_salt=salt,
                    full_name=name,
                    role=role,
                    is_active=True,
                    failed_login_attempts=0
                )
                db.add(new_u)
                print(f"  -> Seeded {role} account: {email}")
            else:
                # Ensure correct role
                if existing.role != role and role in ["SUPER_ADMIN", "ADMIN"]:
                    existing.role = role
                print(f"  -> Account exists: {email} (Role: {existing.role})")
        db.commit()

    finally:
        db.close()
    
    print("Phase 7 Database Migration complete!")


if __name__ == "__main__":
    run_migration()
