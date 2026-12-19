"""Categories, Bahrain locations, and public site bootstrap endpoints."""
from fastapi import APIRouter

from app.config import BAHRAIN_LOCATIONS
from app.database import get_db

router = APIRouter(prefix="/api", tags=["categories"])


@router.get("/categories")
def list_categories(include_inactive: bool = False):
    with get_db() as db:
        where = "" if include_inactive else "WHERE c.is_active = 1"
        cats = db.fetchall(
            f"""SELECT c.*,
                 (SELECT COUNT(*) FROM listings l WHERE l.category_id = c.id AND l.status = 'approved') AS listings_count
                FROM categories c {where}
                ORDER BY c.sort_order ASC, c.id ASC"""
        )
        subs = db.fetchall(
            "SELECT * FROM subcategories WHERE is_active = 1 ORDER BY sort_order ASC, id ASC"
        )
        sub_map = {}
        for s in subs:
            sub_map.setdefault(s["category_id"], []).append(s)
        for c in cats:
            c["subcategories"] = sub_map.get(c["id"], [])
    return {"categories": cats}


@router.get("/locations")
def list_locations():
    return {"locations": BAHRAIN_LOCATIONS}


@router.get("/site/bootstrap")
def site_bootstrap():
    with get_db() as db:
        settings_rows = db.fetchall("SELECT key, value FROM platform_settings")
        settings = {r["key"]: r["value"] for r in settings_rows}
        announcements = db.fetchall(
            "SELECT id, title_en, title_ar, body_en, body_ar, type, created_at FROM announcements WHERE is_active = 1 ORDER BY id DESC LIMIT 5"
        )
        pages = db.fetchall("SELECT slug, title_en, title_ar, content_en, content_ar, updated_at FROM static_pages")
    return {
        "settings": settings,
        "announcements": announcements,
        "pages": {p["slug"]: p for p in pages},
        "locations": BAHRAIN_LOCATIONS,
    }
