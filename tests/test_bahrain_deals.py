"""Comprehensive End-to-End Test Suite for GCC FIND GOODS."""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

# Use isolated temp DB and uploads folder for tests
TMP_DIR = tempfile.mkdtemp(prefix="bahrain_deals_test_")
os.environ["SQLITE_DB_PATH"] = str(Path(TMP_DIR) / "test.db")
os.environ["UPLOAD_DIR"] = str(Path(TMP_DIR) / "uploads")
os.environ["APP_SECRET_KEY"] = "test-secret-key-bahrain-deals"
os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from app.database import get_db, init_db, utc_now
from app.main import app
from app.security import hash_password


def _make_test_png() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (320, 240), color=(200, 16, 46))
    img.save(buf, format="PNG")
    return buf.getvalue()


class BahrainDealsE2ETest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = TestClient(app)

    def test_01_bootstrap_seo_and_categories(self):
        r = self.client.get("/healthz")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        r = self.client.get("/api/categories")
        self.assertEqual(r.status_code, 200)
        cats = r.json()["categories"]
        self.assertEqual(len(cats), 14)

        r = self.client.get("/api/site/bootstrap")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["locations"]), 16)
        self.assertEqual(r.json()["settings"]["site_name"], "GCC FIND GOODS")
        self.assertEqual(r.json()["settings"]["site_name_ar"], "جي سي سي فايند جودز")
        self.assertEqual(r.json()["settings"]["logo_url"], "/static/logo.png")
        self.assertIn("GCC FIND GOODS", r.json()["pages"]["about"]["content_en"])

        self.assertEqual(self.client.get("/robots.txt").status_code, 200)
        self.assertEqual(self.client.get("/sitemap.xml").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/static/logo.png").status_code, 200)
        self.assertEqual(self.client.get("/static/favicon/favicon-32x32.png").status_code, 200)

    def test_02_registration_login_and_listing_workflow(self):
        # Register Seller
        reg = self.client.post("/api/auth/register", json={
            "full_name": "Ali Hassan",
            "email": "ali@example.bh",
            "phone": "+97339001122",
            "password": "Password123",
            "confirm_password": "Password123",
            "account_type": "individual",
            "location": "seef",
        })
        self.assertEqual(reg.status_code, 200, reg.text)
        token = reg.json()["access_token"]
        seller_id = reg.json()["user"]["id"]
        headers = {"Authorization": f"Bearer {token}"}

        # Duplicate registration blocked
        dup_reg = self.client.post("/api/auth/register", json={
            "full_name": "Ali Hassan",
            "email": "ali@example.bh",
            "password": "Password123",
            "confirm_password": "Password123",
        })
        self.assertEqual(dup_reg.status_code, 409)

        # Resend email verification and verify
        with get_db() as db:
            old_token = db.fetchone("SELECT email_verify_token FROM users WHERE email = ?", ("ali@example.bh",))["email_verify_token"]
        resend = self.client.post("/api/auth/resend-verification", headers=headers)
        self.assertEqual(resend.status_code, 200, resend.text)
        self.assertTrue(resend.json()["sent"])
        with get_db() as db:
            new_token = db.fetchone("SELECT email_verify_token FROM users WHERE email = ?", ("ali@example.bh",))["email_verify_token"]
        self.assertNotEqual(new_token, old_token)
        verify = self.client.post(f"/api/auth/verify-email?token={new_token}")
        self.assertEqual(verify.status_code, 200, verify.text)
        me = self.client.get("/api/auth/me", headers=headers)
        self.assertTrue(me.json()["user"]["email_verified"])

        # Complete profile controls
        avatar = self.client.post(
            "/api/auth/avatar",
            files={"file": ("avatar.png", _make_test_png(), "image/png")},
            headers=headers,
        )
        self.assertEqual(avatar.status_code, 200, avatar.text)
        profile = self.client.put("/api/auth/profile", json={
            "location": "muharraq",
            "account_type": "business",
            "profile_visible": False,
            "show_phone_public": False,
        }, headers=headers)
        self.assertEqual(profile.status_code, 200, profile.text)
        updated_user = profile.json()["user"]
        self.assertEqual(updated_user["location"], "muharraq")
        self.assertEqual(updated_user["account_type"], "business")
        self.assertFalse(updated_user["profile_visible"])
        self.assertFalse(updated_user["show_phone_public"])

        # Password reset flow
        reset_request = self.client.post("/api/auth/password-reset/request", json={"email": "ali@example.bh"})
        self.assertEqual(reset_request.status_code, 200)
        with get_db() as db:
            reset_user = db.fetchone("SELECT password_reset_token FROM users WHERE email = ?", ("ali@example.bh",))
        self.assertTrue(reset_user["password_reset_token"])
        reset_confirm = self.client.post("/api/auth/password-reset/confirm", json={
            "token": reset_user["password_reset_token"],
            "new_password": "NewPassword123",
        })
        self.assertEqual(reset_confirm.status_code, 200, reset_confirm.text)
        login = self.client.post("/api/auth/login", json={
            "email": "ali@example.bh",
            "password": "NewPassword123",
        })
        self.assertEqual(login.status_code, 200)

        # Upload real PNG image -> Pillow WebP + thumb
        up = self.client.post(
            "/api/listings/upload-image",
            files={"file": ("phone.png", _make_test_png(), "image/png")},
            headers=headers,
        )
        self.assertEqual(up.status_code, 200, up.text)
        img_data = up.json()
        self.assertTrue(img_data["url"].endswith(".webp"))
        self.assertTrue(img_data["thumb_url"].endswith("_thumb.webp"))

        # Prohibited item blocked
        bad = self.client.post("/api/listings", json={
            "category_id": 14,
            "title": "Illegal firearm for sale",
            "description": "Selling a handgun with ammunition in Manama.",
            "price_bhd": 100.0,
            "location": "manama",
        }, headers=headers)
        self.assertEqual(bad.status_code, 400)

        # Create valid listing with privacy controls (show_phone=True, show_email=False)
        create = self.client.post("/api/listings", json={
            "category_id": 4,
            "title": "iPhone 15 Pro Max 256GB Titanium",
            "description": "Mint condition with box and warranty in Seef District.",
            "price_bhd": 385.0,
            "price_negotiable": True,
            "location": "seef",
            "condition": "used",
            "contact_phone": "+97339001122",
            "contact_email": "ali@example.bh",
            "contact_whatsapp": "+97339001122",
            "show_phone": True,
            "show_email": False,
            "show_whatsapp": True,
            "images": [img_data],
        }, headers=headers)
        self.assertEqual(create.status_code, 200, create.text)
        listing_id = create.json()["id"]
        self.assertEqual(create.json()["status"], "approved")

        # In-app buyer-seller messaging
        buyer = self.client.post("/api/auth/register", json={
            "full_name": "Buyer Hassan",
            "email": "buyer@example.bh",
            "password": "BuyerPassword123",
            "confirm_password": "BuyerPassword123",
        })
        self.assertEqual(buyer.status_code, 200, buyer.text)
        buyer_headers = {"Authorization": f"Bearer {buyer.json()['access_token']}"}
        conversation = self.client.post("/api/messages/conversations", json={
            "listing_id": listing_id,
        }, headers=buyer_headers)
        self.assertEqual(conversation.status_code, 200, conversation.text)
        conversation_id = conversation.json()["conversation_id"]
        sent = self.client.post(f"/api/messages/conversations/{conversation_id}/messages", json={
            "body": "Is this phone still available?",
        }, headers=buyer_headers)
        self.assertEqual(sent.status_code, 200, sent.text)
        thread = self.client.get(f"/api/messages/conversations/{conversation_id}", headers=buyer_headers)
        self.assertEqual(thread.status_code, 200, thread.text)
        self.assertEqual(thread.json()["messages"][0]["body"], "Is this phone still available?")
        seller_conversations = self.client.get("/api/messages/conversations", headers=headers)
        self.assertEqual(seller_conversations.status_code, 200)
        self.assertEqual(len(seller_conversations.json()["conversations"]), 1)

        # Duplicate listing blocked
        dup_ad = self.client.post("/api/listings", json={
            "category_id": 4,
            "title": "iPhone 15 Pro Max 256GB Titanium",
            "description": "Duplicate attempt with same title and category.",
            "location": "seef",
        }, headers=headers)
        self.assertEqual(dup_ad.status_code, 409)

        # Update listing
        update = self.client.put(f"/api/listings/{listing_id}", json={
            "title": "iPhone 15 Pro Max 256GB Titanium Updated",
            "description": "Mint condition with box and warranty in Seef District. Updated details.",
            "price_bhd": 390.0,
        }, headers=headers)
        self.assertEqual(update.status_code, 200, update.text)
        updated_detail = self.client.get(f"/api/listings/{listing_id}", headers=headers)
        self.assertEqual(updated_detail.status_code, 200)
        self.assertEqual(updated_detail.json()["listing"]["title"], "iPhone 15 Pro Max 256GB Titanium Updated")

        # Seller profile
        hidden_profile = self.client.get(f"/api/listings/seller/{seller_id}")
        self.assertEqual(hidden_profile.status_code, 404)
        show_profile = self.client.put("/api/auth/profile", json={
            "profile_visible": True,
        }, headers=headers)
        self.assertEqual(show_profile.status_code, 200, show_profile.text)
        seller_profile = self.client.get(f"/api/listings/seller/{seller_id}")
        self.assertEqual(seller_profile.status_code, 200, seller_profile.text)
        self.assertEqual(seller_profile.json()["seller"]["id"], seller_id)
        self.assertEqual(len(seller_profile.json()["listings"]), 1)

        # Search & filter
        search = self.client.get("/api/listings?q=iPhone&location=seef&min_price=300&max_price=500")
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.json()["total"], 1)

        # Radius search
        near = self.client.get("/api/listings?near_location=seef&radius_km=5")
        self.assertEqual(near.status_code, 200)
        self.assertEqual(near.json()["total"], 1)
        far = self.client.get("/api/listings?near_location=amwaj-islands&radius_km=5")
        self.assertEqual(far.status_code, 200)
        self.assertEqual(far.json()["total"], 0)

        # Condition filter
        condition_search = self.client.get("/api/listings?q=iPhone&condition=used")
        self.assertEqual(condition_search.status_code, 200)
        self.assertEqual(condition_search.json()["total"], 1)
        wrong_condition = self.client.get("/api/listings?q=iPhone&condition=new")
        self.assertEqual(wrong_condition.status_code, 200)
        self.assertEqual(wrong_condition.json()["total"], 0)

        # Pagination
        page_one = self.client.get("/api/listings?q=iPhone&page=1&limit=1")
        self.assertEqual(page_one.status_code, 200)
        self.assertEqual(page_one.json()["total"], 1)
        self.assertEqual(len(page_one.json()["listings"]), 1)
        page_two = self.client.get("/api/listings?q=iPhone&page=2&limit=1")
        self.assertEqual(page_two.status_code, 200)
        self.assertEqual(page_two.json()["total"], 1)
        self.assertEqual(page_two.json()["listings"], [])

        # Public detail view respects show_email=False and increments views
        detail = self.client.get(f"/api/listings/{listing_id}")
        self.assertEqual(detail.status_code, 200)
        ad = detail.json()["listing"]
        self.assertEqual(ad["contact_phone"], "+97339001122")
        self.assertEqual(ad["contact_email"], "")  # hidden by seller preference!
        self.assertEqual(ad["views_count"], 1)

        # Favorite & Report
        fav = self.client.post(f"/api/listings/{listing_id}/favorite", headers=headers)
        self.assertTrue(fav.json()["favorited"])

        rep = self.client.post(f"/api/listings/{listing_id}/report", json={
            "reason": "Wrong category",
            "details": "Test report",
        }, headers=headers)
        self.assertEqual(rep.status_code, 200)

        # Pause, resume, mark sold
        self.assertEqual(self.client.post(f"/api/listings/{listing_id}/status?action=pause", headers=headers).json()["status"], "paused")
        self.assertEqual(self.client.post(f"/api/listings/{listing_id}/status?action=resume", headers=headers).json()["status"], "approved")

        # Regular user blocked from Admin Panel
        self.assertEqual(self.client.get("/api/admin/overview", headers=headers).status_code, 403)

    def test_04_saved_search_alerts(self):
        seller = self.client.post("/api/auth/register", json={
            "full_name": "Search Seller",
            "email": "search-seller@example.bh",
            "password": "Password123",
            "confirm_password": "Password123",
        })
        self.assertEqual(seller.status_code, 200, seller.text)
        seller_headers = {"Authorization": f"Bearer {seller.json()['access_token']}"}

        buyer = self.client.post("/api/auth/register", json={
            "full_name": "Search Buyer",
            "email": "search-buyer@example.bh",
            "password": "Password123",
            "confirm_password": "Password123",
        })
        self.assertEqual(buyer.status_code, 200, buyer.text)
        buyer_headers = {"Authorization": f"Bearer {buyer.json()['access_token']}"}

        saved = self.client.post("/api/searches", json={
            "name": "Used iPhone in Seef",
            "query": "iPhone",
            "category": "electronics-mobiles",
            "location": "seef",
            "condition": "used",
            "min_price": 300,
            "max_price": 500,
            "alert_enabled": True,
        }, headers=buyer_headers)
        self.assertEqual(saved.status_code, 200, saved.text)

        listing = self.client.post("/api/listings", json={
            "category_id": 4,
            "title": "iPhone 15 for sale",
            "description": "Used iPhone 15 in excellent condition.",
            "price_bhd": 420,
            "location": "seef",
            "condition": "used",
        }, headers=seller_headers)
        self.assertEqual(listing.status_code, 200, listing.text)

        notifications = self.client.get("/api/auth/notifications", headers=buyer_headers)
        self.assertEqual(notifications.status_code, 200)
        self.assertTrue(any(n["type"] == "search_alert" for n in notifications.json()["notifications"]))

        searches = self.client.get("/api/searches", headers=buyer_headers)
        self.assertEqual(searches.status_code, 200)
        self.assertEqual(len(searches.json()["searches"]), 1)
        search_id = searches.json()["searches"][0]["id"]
        alert = self.client.post(f"/api/searches/{search_id}/alerts", json={
            "alert_enabled": False,
        }, headers=buyer_headers)
        self.assertEqual(alert.status_code, 200)
        self.assertFalse(alert.json()["alert_enabled"])
        deleted = self.client.delete(f"/api/searches/{search_id}", headers=buyer_headers)
        self.assertEqual(deleted.status_code, 200)

    def test_05_account_deletion(self):
        user = self.client.post("/api/auth/register", json={
            "full_name": "Delete Me",
            "email": "delete-me@example.bh",
            "password": "Password123",
            "confirm_password": "Password123",
        })
        self.assertEqual(user.status_code, 200, user.text)
        headers = {"Authorization": f"Bearer {user.json()['access_token']}"}
        deleted = self.client.post("/api/auth/delete-account", json={
            "current_password": "Password123",
            "confirmation": "DELETE",
        }, headers=headers)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertTrue(deleted.json()["deleted"])
        me = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me.status_code, 401)

    def test_03_super_admin_panel(self):
        # Bootstrap Super Admin directly in DB
        now = utc_now()
        with get_db() as db:
            db.execute(
                """INSERT INTO users (full_name, email, password_hash, role, account_type, is_verified, email_verified, status, created_at, updated_at)
                   VALUES ('Owner', 'owner@bahraindeals.bh', ?, 'super_admin', 'business', 1, 1, 'active', ?, ?)""",
                (hash_password("SuperSecure123!"), now, now),
            )

        # Separate admin login
        adm_login = self.client.post("/api/auth/admin-login", json={
            "email": "owner@bahraindeals.bh",
            "password": "SuperSecure123!",
        })
        self.assertEqual(adm_login.status_code, 200, adm_login.text)
        adm_headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

        ov = self.client.get("/api/admin/overview", headers=adm_headers)
        self.assertEqual(ov.status_code, 200)
        kpis = ov.json()["kpis"]
        self.assertGreaterEqual(kpis["total_users"], 2)
        self.assertGreaterEqual(kpis["approved_ads"], 1)

        # Feature listing #1
        mod = self.client.post("/api/admin/listings/1/moderate", json={"action": "feature"}, headers=adm_headers)
        self.assertEqual(mod.status_code, 200)

        # Resolve report #1
        res_rep = self.client.post("/api/admin/reports/1/resolve", json={"status": "resolved", "admin_note": "Checked"}, headers=adm_headers)
        self.assertEqual(res_rep.status_code, 200)

        # Update settings & verify audit log
        upd_set = self.client.put("/api/admin/settings", json={"ad_expiry_days": "45"}, headers=adm_headers)
        self.assertEqual(upd_set.status_code, 200)

        logs = self.client.get("/api/admin/audit-logs", headers=adm_headers)
        self.assertEqual(logs.status_code, 200)
        self.assertGreaterEqual(len(logs.json()["audit_logs"]), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
