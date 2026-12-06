"""
Cryptographic security utilities for TraceX Sentinel 2.0.

Adheres strictly to NIST SP 800-63B standards:
- Passwords hashed using PBKDF2-HMAC-SHA256 with 600,000 iterations and 32-byte salt.
- Cryptographically secure 6-digit OTP generation using secrets module.
- Single-use OTPs stored exclusively as salted SHA-256 digests; raw values are NEVER persisted.
- Constant-time verification comparisons (hmac.compare_digest) to eliminate timing attacks.
"""

import hashlib
import hmac
import secrets


def hash_password(password: str) -> tuple[str, str]:
    """
    Hash a password using PBKDF2-HMAC-SHA256 with a unique 32-byte salt.
    Returns (hex_hash, hex_salt).
    """
    salt = secrets.token_hex(32)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        600_000,
    )
    return derived.hex(), salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    """
    Verify a plaintext password against the stored PBKDF2-HMAC-SHA256 hash in constant time.
    """
    try:
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            600_000,
        )
        return hmac.compare_digest(derived.hex(), stored_hash)
    except Exception:
        return False


def generate_otp() -> str:
    """
    Generate a 6-digit cryptographically secure numeric one-time password (OTP).
    """
    return "".join(secrets.choice("0123456789") for _ in range(6))


def hash_otp(otp: str, salt: str) -> str:
    """
    Compute salted SHA-256 digest of an OTP for secure storage.
    """
    return hashlib.sha256((otp + salt).encode("utf-8")).hexdigest()


def verify_otp_hash(otp: str, stored_hash: str, salt: str) -> bool:
    """
    Verify candidate OTP against stored salted digest in constant time.
    """
    computed = hashlib.sha256((otp.strip() + salt).encode("utf-8")).hexdigest()
    return hmac.compare_digest(computed, stored_hash)


def generate_token(nbytes: int = 32) -> str:
    """
    Generate a high-entropy URL-safe authentication token.
    """
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """
    Hash a bearer or session token using SHA-256 for secure database lookup.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def mask_email(email: str) -> str:
    """
    Mask an email address for public display without exposing full identity.
    e.g. 'admin@tracex.sentinel' -> 'ad***@tracex.sentinel'
    """
    if "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[:2] + "***"
    return f"{masked_local}@{domain}"

