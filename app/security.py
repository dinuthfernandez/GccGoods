"""Security utilities: PBKDF2 password hashing, HMAC-signed tokens, RBAC, rate limiting, and XSS sanitization."""
import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import time
from collections import defaultdict
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import APP_SECRET_KEY
from app.database import get_db

bearer_scheme = HTTPBearer(auto_error=False)

# In-memory sliding-window rate limiter (per IP + route bucket)
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def rate_limit(key_prefix: str, max_requests: int = 30, window_seconds: int = 60):
    def _dep(request: Request):
        client_ip = request.client.host if request.client else "unknown"
        bucket_key = f"{key_prefix}:{client_ip}"
        now = time.time()
        window_start = now - window_seconds
        entries = [t for t in _RATE_BUCKETS[bucket_key] if t > window_start]
        if len(entries) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )
        entries.append(now)
        _RATE_BUCKETS[bucket_key] = entries
    return _dep


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iter_str))
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(user_id: int, role: str, expires_in_seconds: int = 86400 * 7) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "exp": int(time.time()) + expires_in_seconds,
        "jti": secrets.token_hex(8),
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(APP_SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode().rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(APP_SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode().rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def sanitize_text(value: str) -> str:
    return html.escape(value.strip(), quote=False) if value else ""


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[dict]:
    if not credentials or not credentials.credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload:
        return None
    with get_db() as db:
        user = db.fetchone(
            "SELECT id, full_name, email, phone, role, account_type, avatar_url, bio, location, profile_visible, show_phone_public, is_verified, email_verified, status, created_at FROM users WHERE id = ?",
            (payload["sub"],),
        )
    if not user or user["status"] != "active":
        return None
    return user


def get_current_user(user: Optional[dict] = Depends(get_optional_user)) -> dict:
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] not in ("admin", "super_admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required.")
    return user


def require_super_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "super_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin access required.")
    return user


def log_audit(db, actor: Optional[dict], action: str, target_type: str = "", target_id: str = "", details: str = "", ip: str = ""):
    from app.database import utc_now
    db.execute(
        """INSERT INTO audit_logs (actor_id, actor_email, action, target_type, target_id, details, ip_address, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            actor["id"] if actor else None,
            actor["email"] if actor else "system",
            action,
            target_type,
            str(target_id),
            details,
            ip,
            utc_now(),
        ),
    )
