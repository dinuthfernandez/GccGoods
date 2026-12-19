"""Email & In-App Notification System (SMTP configurable via env or Admin Settings)."""
import smtplib
from email.message import EmailMessage
from typing import Optional

from app.config import APP_NAME, SMTP_FROM, SMTP_HOST, SMTP_PASS, SMTP_PORT, SMTP_USER
from app.database import utc_now


def send_email_notification(to_email: str, subject: str, body_text: str) -> bool:
    """Send email via configured SMTP server. Silently returns False if SMTP is not configured."""
    if not (SMTP_HOST and SMTP_USER and SMTP_PASS and to_email):
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = f"[{APP_NAME}] {subject}"
        msg["From"] = SMTP_FROM
        msg["To"] = to_email
        msg.set_content(body_text)
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
        return True
    except Exception:
        return False


def create_notification(
    db,
    user_id: int,
    ntype: str,
    title_en: str,
    title_ar: str,
    body_en: str,
    body_ar: str,
    link: str = "",
    email_to: Optional[str] = None,
):
    db.execute(
        """INSERT INTO notifications (user_id, type, title_en, title_ar, body_en, body_ar, link, is_read, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
        (user_id, ntype, title_en, title_ar, body_en, body_ar, link, utc_now()),
    )
    if email_to:
        send_email_notification(email_to, title_en, f"{body_en}\n\n{link}".strip())
