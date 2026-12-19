"""Bootstrap a Super Admin account securely from CLI or environment variables."""
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import get_db, init_db, utc_now
from app.security import hash_password


def main():
    init_db()
    email = os.getenv("ADMIN_EMAIL") or input("Super Admin Email [admin@bahraindeals.bh]: ").strip() or "admin@bahraindeals.bh"
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Super Admin Password (min 8 chars): ")
    if len(password) < 8:
        print("Error: Password must be at least 8 characters.")
        sys.exit(1)

    now = utc_now()
    with get_db() as db:
        existing = db.fetchone("SELECT id FROM users WHERE email = ?", (email.lower(),))
        if existing:
            db.execute(
                "UPDATE users SET role = 'super_admin', password_hash = ?, status = 'active', is_verified = 1, email_verified = 1, updated_at = ? WHERE id = ?",
                (hash_password(password), now, existing["id"]),
            )
            print(f"Updated existing account '{email}' to Super Admin.")
        else:
            db.execute(
                """INSERT INTO users (full_name, email, phone, password_hash, role, account_type, is_verified, email_verified, status, created_at, updated_at)
                   VALUES ('Platform Owner', ?, '', ?, 'super_admin', 'business', 1, 1, 'active', ?, ?)""",
                (email.lower(), hash_password(password), now, now),
            )
            print(f"Created Super Admin account '{email}'.")


if __name__ == "__main__":
    main()
