"""Super Admin & Moderation Control Panel routes."""
import re
from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.database import get_db, utc_now
from app.mailer import create_notification
from app.security import log_audit, require_admin, require_super_admin, sanitize_text

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(active|suspended|banned)$")


class UserRoleRequest(BaseModel):
    role: str = Field(..., pattern="^(user|admin|super_admin)$")


class ListingModerateRequest(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|feature|unfeature|mark_suspicious|clear_suspicious|remove)$")
    reason: str = Field("", max_length=500)


class CategoryCreateRequest(BaseModel):
    name_en: str = Field(..., min_length=2, max_length=80)
    name_ar: str = Field(..., min_length=2, max_length=80)
    slug: str = Field("", max_length=80)
    icon: str = Field("grid", max_length=40)
    sort_order: int = 99
    is_active: bool = True


class SubcategoryCreateRequest(BaseModel):
    category_id: int
    name_en: str = Field(..., min_length=2, max_length=80)
    name_ar: str = Field(..., min_length=2, max_length=80)
    slug: str = Field("", max_length=80)
    sort_order: int = 99


class AnnouncementRequest(BaseModel):
    title_en: str = Field(..., min_length=2, max_length=150)
    title_ar: str = Field(..., min_length=2, max_length=150)
    body_en: str = Field(..., min_length=2, max_length=600)
    body_ar: str = Field(..., min_length=2, max_length=600)
    type: str = Field("info")


class StaticPageUpdateRequest(BaseModel):
    title_en: str
    title_ar: str
    content_en: str
    content_ar: str


class ReportResolveRequest(BaseModel):
    status: str = Field(..., pattern="^(investigating|resolved|dismissed)$")
    admin_note: str = Field("", max_length=600)


class BroadcastNotificationRequest(BaseModel):
    title_en: str
    title_ar: str
    body_en: str
    body_ar: str


def _slug(s: str) -> str:
    out = re.sub(r"[^a-zA-Z0-9\s-]", "", s.lower()).strip()
    return re.sub(r"[\s_-]+", "-", out) or "item"


@router.get("/overview")
def admin_overview(admin: dict = Depends(require_admin)):
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with get_db() as db:
        u_stats = db.fetchone(
            """SELECT
                 COUNT(*) AS total_users,
                 SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_users,
                 SUM(CASE WHEN created_at LIKE ? THEN 1 ELSE 0 END) AS new_today
               FROM users""",
            (f"{today_prefix}%",),
        )
        l_stats = db.fetchone(
            """SELECT
                 COUNT(*) AS total_ads,
                 SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_ads,
                 SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_ads,
                 SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_ads,
                 SUM(CASE WHEN status = 'expired' THEN 1 ELSE 0 END) AS expired_ads,
                 COALESCE(SUM(views_count), 0) AS total_ad_views
               FROM listings WHERE status != 'removed'"""
        )
        rep_open = db.fetchone("SELECT COUNT(*) AS cnt FROM reports WHERE status IN ('open', 'investigating')")
        cat_cnt = db.fetchone("SELECT COUNT(*) AS cnt FROM categories WHERE is_active = 1")
        daily_visitors = db.fetchone(
            "SELECT COUNT(*) AS cnt FROM page_views WHERE created_at LIKE ?",
            (f"{today_prefix}%",),
        )
        popular_cats = db.fetchall(
            """SELECT c.slug, c.name_en, c.name_ar, COUNT(l.id) AS ads_count
               FROM categories c
               LEFT JOIN listings l ON l.category_id = c.id AND l.status = 'approved'
               GROUP BY c.id
               ORDER BY ads_count DESC LIMIT 6"""
        )
        top_keywords = db.fetchall(
            """SELECT LOWER(query) AS keyword, COUNT(*) AS hits
               FROM search_logs WHERE TRIM(query) != ''
               GROUP BY LOWER(query) ORDER BY hits DESC LIMIT 8"""
        )
        active_sellers = db.fetchall(
            """SELECT u.id, u.full_name, u.email, u.account_type, COUNT(l.id) AS ads_count
               FROM users u
               JOIN listings l ON l.user_id = u.id AND l.status = 'approved'
               GROUP BY u.id ORDER BY ads_count DESC LIMIT 6"""
        )
        recent_activity = db.fetchall(
            "SELECT actor_email, action, target_type, target_id, details, created_at FROM audit_logs ORDER BY id DESC LIMIT 15"
        )

    return {
        "kpis": {
            "total_users": u_stats["total_users"] or 0,
            "active_users": u_stats["active_users"] or 0,
            "new_registrations_today": u_stats["new_today"] or 0,
            "total_ads": l_stats["total_ads"] or 0,
            "pending_ads": l_stats["pending_ads"] or 0,
            "approved_ads": l_stats["approved_ads"] or 0,
            "rejected_ads": l_stats["rejected_ads"] or 0,
            "expired_ads": l_stats["expired_ads"] or 0,
            "reported_ads": rep_open["cnt"] if rep_open else 0,
            "total_categories": cat_cnt["cnt"] if cat_cnt else 0,
            "daily_visitors": daily_visitors["cnt"] if daily_visitors else 0,
            "total_ad_views": l_stats["total_ad_views"] or 0,
        },
        "popular_categories": popular_cats,
        "most_searched_keywords": top_keywords,
        "most_active_sellers": active_sellers,
        "recent_activity": recent_activity,
    }


@router.get("/users")
def admin_list_users(q: str = "", status_filter: str = "", admin: dict = Depends(require_admin)):
    where = ["1=1"]
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(LOWER(u.full_name) LIKE LOWER(?) OR LOWER(u.email) LIKE LOWER(?) OR u.phone LIKE ?)")
        params.extend([like, like, like])
    if status_filter:
        where.append("u.status = ?")
        params.append(status_filter)

    with get_db() as db:
        rows = db.fetchall(
            f"""SELECT u.id, u.full_name, u.email, u.phone, u.role, u.account_type, u.location,
                       u.is_verified, u.email_verified, u.status, u.created_at, u.last_login_at,
                       (SELECT COUNT(*) FROM listings l WHERE l.user_id = u.id AND l.status != 'removed') AS ads_count
                FROM users u
                WHERE {' AND '.join(where)}
                ORDER BY u.id DESC LIMIT 100""",
            tuple(params),
        )
    return {"users": rows}


@router.post("/users/{user_id}/status")
def admin_set_user_status(user_id: int, payload: UserStatusRequest, request: Request, admin: dict = Depends(require_admin)):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Cannot change your own account status.")
    with get_db() as db:
        target = db.fetchone("SELECT id, email, role FROM users WHERE id = ?", (user_id,))
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        if target["role"] == "super_admin" and admin["role"] != "super_admin":
            raise HTTPException(status_code=403, detail="Only Super Admin can modify another Super Admin.")
        db.execute("UPDATE users SET status = ?, updated_at = ? WHERE id = ?", (payload.status, utc_now(), user_id))
        log_audit(db, admin, f"admin.user.status.{payload.status}", "user", str(user_id), target["email"], request.client.host if request.client else "")
    return {"user_id": user_id, "status": payload.status}


@router.post("/users/{user_id}/verify")
def admin_verify_user(user_id: int, request: Request, verified: bool = True, admin: dict = Depends(require_admin)):
    with get_db() as db:
        db.execute("UPDATE users SET is_verified = ?, updated_at = ? WHERE id = ?", (1 if verified else 0, utc_now(), user_id))
        log_audit(db, admin, "admin.user.verify", "user", str(user_id), f"verified={verified}", request.client.host if request.client else "")
    return {"user_id": user_id, "is_verified": verified}


@router.post("/users/{user_id}/role")
def admin_set_user_role(user_id: int, payload: UserRoleRequest, request: Request, admin: dict = Depends(require_super_admin)):
    with get_db() as db:
        db.execute("UPDATE users SET role = ?, updated_at = ? WHERE id = ?", (payload.role, utc_now(), user_id))
        log_audit(db, admin, "super_admin.user.role", "user", str(user_id), f"role={payload.role}", request.client.host if request.client else "")
    return {"user_id": user_id, "role": payload.role}


@router.delete("/users/{user_id}")
def admin_delete_user(user_id: int, request: Request, admin: dict = Depends(require_super_admin)):
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Cannot delete your own Super Admin account.")
    with get_db() as db:
        target = db.fetchone("SELECT email FROM users WHERE id = ?", (user_id,))
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        log_audit(db, admin, "super_admin.user.delete", "user", str(user_id), target["email"], request.client.host if request.client else "")
    return {"deleted": True}


@router.get("/listings")
def admin_list_ads(status_filter: str = "", category: str = "", location: str = "", admin: dict = Depends(require_admin)):
    where = ["l.status != 'removed'"]
    params: list = []
    if status_filter:
        where.append("l.status = ?")
        params.append(status_filter)
    if category:
        where.append("c.slug = ?")
        params.append(category)
    if location:
        where.append("l.location = ?")
        params.append(location)

    with get_db() as db:
        rows = db.fetchall(
            f"""SELECT l.*, c.slug AS category_slug, c.name_en AS category_name_en,
                       u.full_name AS seller_name, u.email AS seller_email,
                       (SELECT COUNT(*) FROM reports r WHERE r.listing_id = l.id AND r.status = 'open') AS open_reports
                FROM listings l
                JOIN categories c ON c.id = l.category_id
                JOIN users u ON u.id = l.user_id
                WHERE {' AND '.join(where)}
                ORDER BY l.id DESC LIMIT 120""",
            tuple(params),
        )
    return {"listings": rows}


@router.post("/listings/{listing_id}/moderate")
def admin_moderate_listing(listing_id: int, payload: ListingModerateRequest, request: Request, admin: dict = Depends(require_admin)):
    with get_db() as db:
        row = db.fetchone("SELECT l.*, u.email AS seller_email FROM listings l JOIN users u ON u.id = l.user_id WHERE l.id = ?", (listing_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Advertisement not found.")

        now = utc_now()
        act = payload.action
        if act == "approve":
            db.execute("UPDATE listings SET status = 'approved', is_suspicious = 0, rejection_reason = '', updated_at = ? WHERE id = ?", (now, listing_id))
            create_notification(db, row["user_id"], "moderation", "Advertisement Approved", "تمت الموافقة على إعلانك",
                                f"Your advertisement '{row['title']}' is now live.", f"إعلانك '{row['title']}' أصبح منشوراً الآن.",
                                link=f"/#listing/{listing_id}", email_to=row["seller_email"])
        elif act == "reject":
            db.execute("UPDATE listings SET status = 'rejected', rejection_reason = ?, updated_at = ? WHERE id = ?", (sanitize_text(payload.reason), now, listing_id))
            create_notification(db, row["user_id"], "moderation", "Advertisement Rejected", "تم رفض إعلانك",
                                f"Your advertisement '{row['title']}' was rejected: {payload.reason}", f"تم رفض إعلانك '{row['title']}': {payload.reason}",
                                email_to=row["seller_email"])
        elif act == "feature":
            db.execute("UPDATE listings SET is_featured = 1, updated_at = ? WHERE id = ?", (now, listing_id))
        elif act == "unfeature":
            db.execute("UPDATE listings SET is_featured = 0, updated_at = ? WHERE id = ?", (now, listing_id))
        elif act == "mark_suspicious":
            db.execute("UPDATE listings SET is_suspicious = 1, updated_at = ? WHERE id = ?", (now, listing_id))
        elif act == "clear_suspicious":
            db.execute("UPDATE listings SET is_suspicious = 0, updated_at = ? WHERE id = ?", (now, listing_id))
        elif act == "remove":
            db.execute("UPDATE listings SET status = 'removed', updated_at = ? WHERE id = ?", (now, listing_id))

        log_audit(db, admin, f"admin.listing.{act}", "listing", str(listing_id), payload.reason or row["title"], request.client.host if request.client else "")
    return {"listing_id": listing_id, "action": act}


@router.post("/categories")
def admin_create_category(payload: CategoryCreateRequest, request: Request, admin: dict = Depends(require_admin)):
    slug = _slug(payload.slug or payload.name_en)
    with get_db() as db:
        cid = db.insert_and_get_id(
            """INSERT INTO categories (slug, name_en, name_ar, icon, sort_order, is_active, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (slug, sanitize_text(payload.name_en), sanitize_text(payload.name_ar), sanitize_text(payload.icon), payload.sort_order, 1 if payload.is_active else 0, utc_now()),
        )
        log_audit(db, admin, "admin.category.create", "category", str(cid), payload.name_en, request.client.host if request.client else "")
    return {"id": cid, "slug": slug}


@router.put("/categories/{cat_id}")
def admin_update_category(cat_id: int, payload: CategoryCreateRequest, admin: dict = Depends(require_admin)):
    with get_db() as db:
        db.execute(
            "UPDATE categories SET name_en = ?, name_ar = ?, icon = ?, sort_order = ?, is_active = ? WHERE id = ?",
            (sanitize_text(payload.name_en), sanitize_text(payload.name_ar), sanitize_text(payload.icon), payload.sort_order, 1 if payload.is_active else 0, cat_id),
        )
    return {"updated": True}


@router.delete("/categories/{cat_id}")
def admin_delete_category(cat_id: int, request: Request, admin: dict = Depends(require_super_admin)):
    with get_db() as db:
        cnt = db.fetchone("SELECT COUNT(*) AS cnt FROM listings WHERE category_id = ? AND status != 'removed'", (cat_id,))
        if cnt and cnt["cnt"] > 0:
            db.execute("UPDATE categories SET is_active = 0 WHERE id = ?", (cat_id,))
            return {"deactivated": True, "reason": "Category has existing listings so it was deactivated."}
        db.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        log_audit(db, admin, "super_admin.category.delete", "category", str(cat_id), "", request.client.host if request.client else "")
    return {"deleted": True}


@router.post("/subcategories")
def admin_create_subcategory(payload: SubcategoryCreateRequest, admin: dict = Depends(require_admin)):
    slug = _slug(payload.slug or payload.name_en)
    with get_db() as db:
        sid = db.insert_and_get_id(
            "INSERT INTO subcategories (category_id, slug, name_en, name_ar, sort_order, is_active) VALUES (?, ?, ?, ?, ?, 1)",
            (payload.category_id, slug, sanitize_text(payload.name_en), sanitize_text(payload.name_ar), payload.sort_order),
        )
    return {"id": sid, "slug": slug}


@router.delete("/subcategories/{sub_id}")
def admin_delete_subcategory(sub_id: int, admin: dict = Depends(require_admin)):
    with get_db() as db:
        db.execute("DELETE FROM subcategories WHERE id = ?", (sub_id,))
    return {"deleted": True}


@router.post("/announcements")
def admin_create_announcement(payload: AnnouncementRequest, admin: dict = Depends(require_admin)):
    with get_db() as db:
        aid = db.insert_and_get_id(
            """INSERT INTO announcements (title_en, title_ar, body_en, body_ar, type, is_active, created_by, created_at)
               VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
            (sanitize_text(payload.title_en), sanitize_text(payload.title_ar), sanitize_text(payload.body_en), sanitize_text(payload.body_ar), payload.type, admin["id"], utc_now()),
        )
    return {"id": aid}


@router.delete("/announcements/{ann_id}")
def admin_delete_announcement(ann_id: int, admin: dict = Depends(require_admin)):
    with get_db() as db:
        db.execute("DELETE FROM announcements WHERE id = ?", (ann_id,))
    return {"deleted": True}


@router.put("/pages/{slug}")
def admin_update_static_page(slug: str, payload: StaticPageUpdateRequest, admin: dict = Depends(require_admin)):
    with get_db() as db:
        db.execute(
            "UPDATE static_pages SET title_en = ?, title_ar = ?, content_en = ?, content_ar = ?, updated_at = ? WHERE slug = ?",
            (sanitize_text(payload.title_en), sanitize_text(payload.title_ar), sanitize_text(payload.content_en), sanitize_text(payload.content_ar), utc_now(), slug),
        )
    return {"updated": True}


@router.get("/reports")
def admin_list_reports(admin: dict = Depends(require_admin)):
    with get_db() as db:
        rows = db.fetchall(
            """SELECT r.*, l.title AS listing_title, u.email AS reporter_email
               FROM reports r
               LEFT JOIN listings l ON l.id = r.listing_id
               LEFT JOIN users u ON u.id = r.reporter_id
               ORDER BY r.id DESC LIMIT 100"""
        )
    return {"reports": rows}


@router.post("/reports/{report_id}/resolve")
def admin_resolve_report(report_id: int, payload: ReportResolveRequest, request: Request, admin: dict = Depends(require_admin)):
    with get_db() as db:
        db.execute(
            "UPDATE reports SET status = ?, admin_note = ?, resolved_by = ?, resolved_at = ? WHERE id = ?",
            (payload.status, sanitize_text(payload.admin_note), admin["id"], utc_now(), report_id),
        )
        log_audit(db, admin, f"admin.report.{payload.status}", "report", str(report_id), payload.admin_note, request.client.host if request.client else "")
    return {"resolved": True}


@router.get("/analytics")
def admin_analytics(admin: dict = Depends(require_admin)):
    with get_db() as db:
        top_listings = db.fetchall(
            "SELECT id, title, views_count, favorites_count, location FROM listings WHERE status = 'approved' ORDER BY views_count DESC LIMIT 8"
        )
        top_locations = db.fetchall(
            "SELECT location, COUNT(*) AS ads_count FROM listings WHERE status = 'approved' GROUP BY location ORDER BY ads_count DESC LIMIT 10"
        )
        devices = db.fetchall(
            "SELECT device_type, COUNT(*) AS hits FROM page_views GROUP BY device_type"
        )
        daily_ads = db.fetchall(
            "SELECT SUBSTR(created_at, 1, 10) AS day, COUNT(*) AS cnt FROM listings GROUP BY SUBSTR(created_at, 1, 10) ORDER BY day DESC LIMIT 14"
        )
        daily_regs = db.fetchall(
            "SELECT SUBSTR(created_at, 1, 10) AS day, COUNT(*) AS cnt FROM users GROUP BY SUBSTR(created_at, 1, 10) ORDER BY day DESC LIMIT 14"
        )
    return {
        "most_viewed_listings": top_listings,
        "popular_locations": top_locations,
        "device_stats": devices,
        "daily_publications": daily_ads,
        "daily_registrations": daily_regs,
    }


@router.get("/settings")
def admin_get_settings(admin: dict = Depends(require_super_admin)):
    with get_db() as db:
        rows = db.fetchall("SELECT key, value, updated_at FROM platform_settings")
    return {"settings": {r["key"]: r["value"] for r in rows}}


@router.put("/settings")
def admin_update_settings(updates: Dict[str, str], request: Request, admin: dict = Depends(require_super_admin)):
    now = utc_now()
    with get_db() as db:
        for k, v in updates.items():
            db.execute(
                "INSERT INTO platform_settings (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (k.strip(), str(v).strip(), now),
            )
        log_audit(db, admin, "super_admin.settings.update", "settings", "platform", ", ".join(updates.keys()), request.client.host if request.client else "")
    return {"updated": True}


@router.post("/notifications/broadcast")
def admin_broadcast_notification(payload: BroadcastNotificationRequest, admin: dict = Depends(require_super_admin)):
    with get_db() as db:
        users = db.fetchall("SELECT id FROM users WHERE status = 'active'")
        for u in users:
            create_notification(
                db, u["id"], "announcement",
                sanitize_text(payload.title_en), sanitize_text(payload.title_ar),
                sanitize_text(payload.body_en), sanitize_text(payload.body_ar),
            )
    return {"sent_to": len(users)}


@router.get("/audit-logs")
def admin_audit_logs(admin: dict = Depends(require_super_admin)):
    with get_db() as db:
        logs = db.fetchall("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100")
    return {"audit_logs": logs}
