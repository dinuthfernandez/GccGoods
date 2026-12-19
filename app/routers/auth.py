"""Authentication, Registration, Profile, Notifications & User Dashboard routes."""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app.config import APP_BASE_URL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
from app.database import get_db, utc_now
from app.mailer import create_notification, send_email_notification
from app.media import process_and_save_image
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    log_audit,
    rate_limit,
    sanitize_text,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    phone: str = Field("", max_length=30)
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: str = Field(..., min_length=6, max_length=128)
    account_type: str = Field("individual")
    location: str = Field("manama")


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    phone: Optional[str] = Field(None, max_length=30)
    bio: Optional[str] = Field(None, max_length=600)
    location: Optional[str] = None
    account_type: Optional[str] = None
    profile_visible: Optional[bool] = None
    show_phone_public: Optional[bool] = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, max_length=128)


class DeleteAccountRequest(BaseModel):
    current_password: str
    confirmation: str


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=6, max_length=128)


@router.post("/register", dependencies=[Depends(rate_limit("register", 15, 60))])
def register(payload: RegisterRequest, request: Request):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")
    account_type = payload.account_type if payload.account_type in ("individual", "business") else "individual"

    now = utc_now()
    verify_token = secrets.token_urlsafe(24)

    with get_db() as db:
        existing = db.fetchone("SELECT id FROM users WHERE email = ?", (email,))
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        user_id = db.insert_and_get_id(
            """INSERT INTO users (full_name, email, phone, password_hash, role, account_type, location,
                                  is_verified, email_verified, email_verify_token, status, created_at, updated_at, last_login_at)
               VALUES (?, ?, ?, ?, 'user', ?, ?, 0, 0, ?, 'active', ?, ?, ?)""",
            (
                sanitize_text(payload.full_name),
                email,
                sanitize_text(payload.phone),
                hash_password(payload.password),
                account_type,
                sanitize_text(payload.location) or "manama",
                verify_token,
                now,
                now,
                now,
            ),
        )
        verify_link = f"{APP_BASE_URL}/#verify-email?token={verify_token}"
        create_notification(
            db,
            user_id,
            "welcome",
            "Welcome to GCC FIND GOODS",
            "مرحباً بك في جي سي سي فايند جودز",
            f"Your free account is ready. Verify your email using this link: {verify_link}",
            "حسابك المجاني جاهز الآن. يمكنك تفعيل بريدك الإلكتروني عبر الرابط المرفق.",
            link=verify_link,
            email_to=email,
        )
        user = db.fetchone(
            "SELECT id, full_name, email, phone, role, account_type, avatar_url, bio, location, profile_visible, show_phone_public, is_verified, email_verified, status, created_at FROM users WHERE id = ?",
            (user_id,),
        )
        log_audit(db, user, "user.register", "user", str(user_id), f"Account registered ({account_type})", request.client.host if request.client else "")

    token = create_access_token(user["id"], user["role"])
    return {"access_token": token, "token_type": "bearer", "user": user, "email_verification_pending": True}


@router.post("/login", dependencies=[Depends(rate_limit("login", 20, 60))])
def login(payload: LoginRequest, request: Request):
    email = payload.email.strip().lower()
    with get_db() as db:
        user = db.fetchone("SELECT * FROM users WHERE email = ?", (email,))
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if user["status"] != "active":
            raise HTTPException(status_code=403, detail=f"Your account is {user['status']}. Contact support@bahraindeals.bh.")

        db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (utc_now(), user["id"]))
        log_audit(db, user, "user.login", "user", str(user["id"]), "Standard login", request.client.host if request.client else "")

    token = create_access_token(user["id"], user["role"])
    safe_user = {k: v for k, v in user.items() if k not in ("password_hash", "email_verify_token", "password_reset_token")}
    return {"access_token": token, "token_type": "bearer", "user": safe_user}


@router.post("/admin-login", dependencies=[Depends(rate_limit("admin_login", 10, 60))])
def admin_login(payload: LoginRequest, request: Request):
    email = payload.email.strip().lower()
    with get_db() as db:
        user = db.fetchone("SELECT * FROM users WHERE email = ?", (email,))
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid administrator credentials.")
        if user["role"] not in ("admin", "super_admin"):
            raise HTTPException(status_code=403, detail="Unauthorized: administrator privileges required.")
        if user["status"] != "active":
            raise HTTPException(status_code=403, detail="Administrator account is not active.")
        db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (utc_now(), user["id"]))
        log_audit(db, user, "admin.login", "user", str(user["id"]), "Admin panel login", request.client.host if request.client else "")

    token = create_access_token(user["id"], user["role"])
    safe_user = {k: v for k, v in user.items() if k not in ("password_hash", "email_verify_token", "password_reset_token")}
    return {"access_token": token, "token_type": "bearer", "user": safe_user}


@router.get("/google/status")
def google_oauth_status():
    return {
        "configured": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET),
        "client_id": GOOGLE_CLIENT_ID if GOOGLE_CLIENT_ID else None,
        "redirect_uri": f"{APP_BASE_URL}/api/auth/google/callback",
    }


@router.post("/verify-email")
def verify_email(token: str):
    with get_db() as db:
        user = db.fetchone("SELECT id, email FROM users WHERE email_verify_token = ?", (token,))
        if not user:
            raise HTTPException(status_code=400, detail="Invalid or expired verification token.")
        db.execute(
            "UPDATE users SET email_verified = 1, email_verify_token = '', updated_at = ? WHERE id = ?",
            (utc_now(), user["id"]),
        )
    return {"verified": True, "message": "Email verified successfully."}


@router.post("/resend-verification")
def resend_verification(user: dict = Depends(get_current_user)):
    if user["email_verified"]:
        return {"sent": False, "verified": True, "message": "Email is already verified."}

    token = secrets.token_urlsafe(24)
    verify_link = f"{APP_BASE_URL}/#verify-email?token={token}"
    with get_db() as db:
        db.execute(
            "UPDATE users SET email_verify_token = ?, updated_at = ? WHERE id = ?",
            (token, utc_now(), user["id"]),
        )
        create_notification(
            db,
            user["id"],
            "email_verification",
            "Verify your GCC FIND GOODS email",
            "تفعيل بريدك الإلكتروني في جي سي سي فايند جودز",
            f"Use this link to verify your email: {verify_link}",
            "استخدم هذا الرابط لتفعيل بريدك الإلكتروني.",
            link=verify_link,
            email_to=user["email"],
        )
    return {"sent": True, "verified": False, "message": "Verification email sent."}


@router.post("/password-reset/request", dependencies=[Depends(rate_limit("pw_reset", 5, 60))])
def request_password_reset(payload: PasswordResetRequest):
    email = payload.email.strip().lower()
    with get_db() as db:
        user = db.fetchone("SELECT id, email FROM users WHERE email = ?", (email,))
        if user:
            token = secrets.token_urlsafe(24)
            expires = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            db.execute(
                "UPDATE users SET password_reset_token = ?, password_reset_expires = ? WHERE id = ?",
                (token, expires, user["id"]),
            )
            reset_link = f"{APP_BASE_URL}/#reset-password?token={token}"
            send_email_notification(email, "Password Reset Request", f"Reset your GCC FIND GOODS password: {reset_link}")
    return {"message": "If an account exists for that email, a password reset link has been sent."}


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm):
    with get_db() as db:
        user = db.fetchone("SELECT id, password_reset_expires FROM users WHERE password_reset_token = ?", (payload.token,))
        if not user or user["password_reset_expires"] < utc_now():
            raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
        db.execute(
            "UPDATE users SET password_hash = ?, password_reset_token = '', password_reset_expires = '', updated_at = ? WHERE id = ?",
            (hash_password(payload.new_password), utc_now(), user["id"]),
        )
    return {"message": "Password has been reset successfully."}


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"user": user}


@router.put("/profile")
def update_profile(payload: ProfileUpdateRequest, user: dict = Depends(get_current_user)):
    fields = []
    params = []
    if payload.full_name is not None:
        fields.append("full_name = ?")
        params.append(sanitize_text(payload.full_name))
    if payload.phone is not None:
        fields.append("phone = ?")
        params.append(sanitize_text(payload.phone))
    if payload.bio is not None:
        fields.append("bio = ?")
        params.append(sanitize_text(payload.bio))
    if payload.location is not None:
        fields.append("location = ?")
        params.append(sanitize_text(payload.location))
    if payload.account_type in ("individual", "business"):
        fields.append("account_type = ?")
        params.append(payload.account_type)
    if payload.profile_visible is not None:
        fields.append("profile_visible = ?")
        params.append(1 if payload.profile_visible else 0)
    if payload.show_phone_public is not None:
        fields.append("show_phone_public = ?")
        params.append(1 if payload.show_phone_public else 0)

    if not fields:
        return {"user": user}

    fields.append("updated_at = ?")
    params.append(utc_now())
    params.append(user["id"])

    with get_db() as db:
        db.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = ?", tuple(params))
        updated = db.fetchone(
            "SELECT id, full_name, email, phone, role, account_type, avatar_url, bio, location, profile_visible, show_phone_public, is_verified, email_verified, status, created_at FROM users WHERE id = ?",
            (user["id"],),
        )
    return {"user": updated}


@router.post("/avatar")
async def upload_avatar(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    _, thumb_url = await process_and_save_image(file, subfolder="avatars")
    with get_db() as db:
        db.execute("UPDATE users SET avatar_url = ?, updated_at = ? WHERE id = ?", (thumb_url, utc_now(), user["id"]))
    return {"avatar_url": thumb_url}


@router.post("/change-password")
def change_password(payload: PasswordChangeRequest, request: Request, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.fetchone("SELECT password_hash, email FROM users WHERE id = ?", (user["id"],))
        if not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        db.execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?", (hash_password(payload.new_password), utc_now(), user["id"]))
        create_notification(
            db,
            user["id"],
            "security",
            "Password Changed",
            "تم تغيير كلمة المرور",
            "Your account password was recently updated.",
            "تم تحديث كلمة المرور الخاصة بحسابك مؤخراً.",
            email_to=row["email"],
        )
        log_audit(db, user, "user.password_change", "user", str(user["id"]), "Password changed", request.client.host if request.client else "")
    return {"message": "Password updated successfully."}


@router.post("/delete-account")
def delete_account(payload: DeleteAccountRequest, request: Request, user: dict = Depends(get_current_user)):
    if payload.confirmation.strip().upper() != "DELETE":
        raise HTTPException(status_code=400, detail="Type DELETE to confirm account deletion.")

    with get_db() as db:
        row = db.fetchone("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")

        now = utc_now()
        db.execute(
            """UPDATE users SET
                 full_name = 'Deleted Account', email = ?, phone = '', password_hash = '',
                 avatar_url = '', bio = '', profile_visible = 0, show_phone_public = 0,
                 is_verified = 0, email_verified = 0, email_verify_token = '',
                 password_reset_token = '', password_reset_expires = '', status = 'deleted',
                 google_id = '', updated_at = ?
               WHERE id = ?""",
            (f"deleted-{user['id']}@deleted.invalid", now, user["id"]),
        )
        db.execute("UPDATE listings SET status = 'removed', updated_at = ? WHERE user_id = ?", (now, user["id"]))
        db.execute("DELETE FROM favorites WHERE user_id = ?", (user["id"],))
        db.execute("DELETE FROM saved_searches WHERE user_id = ?", (user["id"],))
        db.execute("DELETE FROM notifications WHERE user_id = ?", (user["id"],))
        db.execute("DELETE FROM search_logs WHERE user_id = ?", (user["id"],))
        db.execute("DELETE FROM messages WHERE sender_id = ?", (user["id"],))
        db.execute("DELETE FROM conversations WHERE buyer_id = ? OR seller_id = ?", (user["id"], user["id"]))
        log_audit(db, user, "user.delete", "user", str(user["id"]), "Account deleted", request.client.host if request.client else "")
    return {"deleted": True}


@router.get("/dashboard")
def user_dashboard(user: dict = Depends(get_current_user)):
    with get_db() as db:
        stats = db.fetchone(
            """SELECT
                 COUNT(*) AS total_ads,
                 SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS active_ads,
                 SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_ads,
                 SUM(CASE WHEN status = 'paused' THEN 1 ELSE 0 END) AS paused_ads,
                 SUM(CASE WHEN status = 'sold' THEN 1 ELSE 0 END) AS sold_ads,
                 COALESCE(SUM(views_count), 0) AS total_views,
                 COALESCE(SUM(favorites_count), 0) AS total_favorites_received
               FROM listings WHERE user_id = ?""",
            (user["id"],),
        )
        my_favs = db.fetchone("SELECT COUNT(*) AS cnt FROM favorites WHERE user_id = ?", (user["id"],))
        unread_notifs = db.fetchone("SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = ? AND is_read = 0", (user["id"],))
        activity = db.fetchall(
            "SELECT action, target_type, details, created_at FROM audit_logs WHERE actor_id = ? ORDER BY id DESC LIMIT 15",
            (user["id"],),
        )
    return {
        "stats": {
            "total_ads": stats["total_ads"] or 0,
            "active_ads": stats["active_ads"] or 0,
            "pending_ads": stats["pending_ads"] or 0,
            "paused_ads": stats["paused_ads"] or 0,
            "sold_ads": stats["sold_ads"] or 0,
            "total_views": stats["total_views"] or 0,
            "total_favorites_received": stats["total_favorites_received"] or 0,
            "saved_favorites": my_favs["cnt"] if my_favs else 0,
            "unread_notifications": unread_notifs["cnt"] if unread_notifs else 0,
        },
        "recent_activity": activity,
    }


@router.get("/notifications")
def get_notifications(user: dict = Depends(get_current_user)):
    with get_db() as db:
        items = db.fetchall(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 30",
            (user["id"],),
        )
    return {"notifications": items}


@router.post("/notifications/read")
def mark_notifications_read(user: dict = Depends(get_current_user)):
    with get_db() as db:
        db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
    return {"ok": True}
