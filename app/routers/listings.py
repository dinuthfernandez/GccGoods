"""Listings, Search Engine, Image Upload, Favorites & Reporting routes."""
import math
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field

from app.config import BAHRAIN_LOCATIONS, MAX_IMAGES_PER_LISTING
from app.database import get_db, utc_now
from app.mailer import create_notification
from app.media import process_and_save_image
from app.moderation import check_listing_safety, is_duplicate_listing
from app.routers.searches import notify_saved_search_matches
from app.security import (
    get_current_user,
    get_optional_user,
    log_audit,
    rate_limit,
    sanitize_text,
)

router = APIRouter(prefix="/api/listings", tags=["listings"])


def _locations_within_radius(center_slug: str, radius_km: float) -> list[str]:
    center = next((loc for loc in BAHRAIN_LOCATIONS if loc["slug"] == center_slug), None)
    if not center or "lat" not in center:
        return []
    allowed = []
    for loc in BAHRAIN_LOCATIONS:
        if "lat" not in loc:
            continue
        lat1, lat2 = math.radians(center["lat"]), math.radians(loc["lat"])
        delta_lat = math.radians(loc["lat"] - center["lat"])
        delta_lng = math.radians(loc["lng"] - center["lng"])
        a = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lng / 2) ** 2
        distance = 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        if distance <= radius_km:
            allowed.append(loc["slug"])
    return allowed


class ImageItem(BaseModel):
    url: str
    thumb_url: str


class ListingCreateRequest(BaseModel):
    category_id: int
    subcategory_id: Optional[int] = None
    title: str = Field(..., min_length=3, max_length=160)
    description: str = Field(..., min_length=10, max_length=5000)
    price_bhd: Optional[float] = Field(None, ge=0)
    price_negotiable: bool = False
    location: str = Field("manama", max_length=60)
    condition: str = Field("", max_length=30)
    contact_phone: str = Field("", max_length=30)
    contact_email: str = Field("", max_length=150)
    contact_whatsapp: str = Field("", max_length=30)
    show_phone: bool = True
    show_email: bool = False
    show_whatsapp: bool = True
    images: List[ImageItem] = []
    save_as_draft: bool = False


class ListingUpdateRequest(BaseModel):
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    title: Optional[str] = Field(None, min_length=3, max_length=160)
    description: Optional[str] = Field(None, min_length=10, max_length=5000)
    price_bhd: Optional[float] = Field(None, ge=0)
    price_negotiable: Optional[bool] = None
    location: Optional[str] = None
    condition: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    contact_whatsapp: Optional[str] = None
    show_phone: Optional[bool] = None
    show_email: Optional[bool] = None
    show_whatsapp: Optional[bool] = None
    images: Optional[List[ImageItem]] = None


class ReportRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=120)
    details: str = Field("", max_length=1000)


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF\s-]", "", text.lower()).strip()
    s = re.sub(r"[\s_-]+", "-", s)
    return (s[:70] or "listing")


def _hydrate_listings(db, rows: list[dict], user_id: Optional[int] = None) -> list[dict]:
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    placeholders = ",".join("?" for _ in ids)
    imgs = db.fetchall(
        f"SELECT listing_id, url, thumb_url, sort_order FROM listing_images WHERE listing_id IN ({placeholders}) ORDER BY sort_order ASC, id ASC",
        tuple(ids),
    )
    img_map = {}
    for im in imgs:
        img_map.setdefault(im["listing_id"], []).append({"url": im["url"], "thumb_url": im["thumb_url"]})

    fav_set = set()
    if user_id:
        favs = db.fetchall(
            f"SELECT listing_id FROM favorites WHERE user_id = ? AND listing_id IN ({placeholders})",
            (user_id, *ids),
        )
        fav_set = {f["listing_id"] for f in favs}

    for r in rows:
        r["images"] = img_map.get(r["id"], [])
        r["is_favorited"] = r["id"] in fav_set
        # Enforce seller contact visibility on public list/detail responses
        if not r.get("show_phone"):
            r["contact_phone"] = ""
        if not r.get("show_email"):
            r["contact_email"] = ""
        if not r.get("show_whatsapp"):
            r["contact_whatsapp"] = ""
    return rows


@router.get("")
def search_listings(
    q: str = Query("", max_length=120),
    category: str = Query("", max_length=80),
    subcategory: str = Query("", max_length=80),
    location: str = Query("", max_length=60),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    condition: str = Query("", max_length=30),
    featured: Optional[bool] = None,
    near_location: str = Query("", max_length=60),
    radius_km: Optional[float] = Query(None, ge=0, le=100),
    sort: str = Query("newest"),
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=60),
    user: Optional[dict] = Depends(get_optional_user),
):
    where = ["l.status = 'approved'"]
    params: list = []

    q_clean = q.strip()
    if q_clean:
        like = f"%{q_clean}%"
        where.append("(LOWER(l.title) LIKE LOWER(?) OR LOWER(l.description) LIKE LOWER(?))")
        params.extend([like, like])

    if category:
        where.append("c.slug = ?")
        params.append(category.strip())
    if subcategory:
        where.append("sc.slug = ?")
        params.append(subcategory.strip())
    if location:
        where.append("l.location = ?")
        params.append(location.strip())
    if near_location:
        allowed_locations = _locations_within_radius(near_location.strip(), radius_km if radius_km is not None else 10)
        if not allowed_locations:
            raise HTTPException(status_code=400, detail="Unknown location for radius search.")
        placeholders = ",".join("?" for _ in allowed_locations)
        where.append(f"l.location IN ({placeholders})")
        params.extend(allowed_locations)
    if min_price is not None:
        where.append("l.price_bhd >= ?")
        params.append(min_price)
    if max_price is not None:
        where.append("l.price_bhd <= ?")
        params.append(max_price)
    if condition:
        where.append("l.condition = ?")
        params.append(condition.strip())
    if featured is True:
        where.append("l.is_featured = 1")

    order_map = {
        "newest": "l.is_featured DESC, l.created_at DESC",
        "oldest": "l.created_at ASC",
        "price_asc": "CASE WHEN l.price_bhd IS NULL THEN 1 ELSE 0 END ASC, l.price_bhd ASC, l.created_at DESC",
        "price_desc": "CASE WHEN l.price_bhd IS NULL THEN 1 ELSE 0 END ASC, l.price_bhd DESC, l.created_at DESC",
        "popular": "l.views_count DESC, l.created_at DESC",
    }
    order_by = order_map.get(sort, order_map["newest"])
    where_sql = " AND ".join(where)
    offset = (page - 1) * limit

    with get_db() as db:
        count_row = db.fetchone(
            f"""SELECT COUNT(*) AS cnt
                FROM listings l
                JOIN categories c ON c.id = l.category_id
                LEFT JOIN subcategories sc ON sc.id = l.subcategory_id
                WHERE {where_sql}""",
            tuple(params),
        )
        total = count_row["cnt"] if count_row else 0

        rows = db.fetchall(
            f"""SELECT l.*,
                       c.slug AS category_slug, c.name_en AS category_name_en, c.name_ar AS category_name_ar,
                       sc.slug AS subcategory_slug, sc.name_en AS subcategory_name_en, sc.name_ar AS subcategory_name_ar,
                       u.full_name AS seller_name, u.account_type AS seller_account_type, u.is_verified AS seller_verified,
                       u.avatar_url AS seller_avatar
                FROM listings l
                JOIN categories c ON c.id = l.category_id
                LEFT JOIN subcategories sc ON sc.id = l.subcategory_id
                JOIN users u ON u.id = l.user_id
                WHERE {where_sql}
                ORDER BY {order_by}
                LIMIT ? OFFSET ?""",
            (*params, limit, offset),
        )
        hydrated = _hydrate_listings(db, rows, user["id"] if user else None)

        if q_clean:
            db.execute(
                """INSERT INTO search_logs (query, category_slug, location, results_count, user_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (q_clean[:100], category, location, total, user["id"] if user else None, utc_now()),
            )

    return {"listings": hydrated, "total": total, "page": page, "limit": limit}


@router.get("/suggestions")
def search_suggestions(q: str = Query("", min_length=1, max_length=80)):
    like = f"%{q.strip()}%"
    with get_db() as db:
        titles = db.fetchall(
            "SELECT DISTINCT title FROM listings WHERE status = 'approved' AND LOWER(title) LIKE LOWER(?) ORDER BY views_count DESC LIMIT 6",
            (like,),
        )
        cats = db.fetchall(
            "SELECT slug, name_en, name_ar FROM categories WHERE is_active = 1 AND (LOWER(name_en) LIKE LOWER(?) OR name_ar LIKE ?) LIMIT 4",
            (like, like),
        )
    return {
        "titles": [t["title"] for t in titles],
        "categories": cats,
    }


@router.get("/popular-searches")
def popular_searches():
    with get_db() as db:
        rows = db.fetchall(
            """SELECT LOWER(query) AS keyword, COUNT(*) AS hits
               FROM search_logs
               WHERE TRIM(query) != ''
               GROUP BY LOWER(query)
               ORDER BY hits DESC
               LIMIT 10"""
        )
    return {"keywords": rows}


@router.post("/upload-image", dependencies=[Depends(rate_limit("upload_img", 30, 60))])
async def upload_listing_image(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    full_url, thumb_url = await process_and_save_image(file, subfolder="listings")
    return {"url": full_url, "thumb_url": thumb_url}


@router.get("/my/all")
def my_listings(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.fetchall(
            """SELECT l.*, c.slug AS category_slug, c.name_en AS category_name_en, c.name_ar AS category_name_ar,
                      sc.name_en AS subcategory_name_en, sc.name_ar AS subcategory_name_ar
               FROM listings l
               JOIN categories c ON c.id = l.category_id
               LEFT JOIN subcategories sc ON sc.id = l.subcategory_id
               WHERE l.user_id = ? AND l.status != 'removed'
               ORDER BY l.created_at DESC""",
            (user["id"],),
        )
        ids = [r["id"] for r in rows]
        if ids:
            ph = ",".join("?" for _ in ids)
            imgs = db.fetchall(
                f"SELECT listing_id, url, thumb_url FROM listing_images WHERE listing_id IN ({ph}) ORDER BY sort_order ASC, id ASC",
                tuple(ids),
            )
            img_map = {}
            for im in imgs:
                img_map.setdefault(im["listing_id"], []).append({"url": im["url"], "thumb_url": im["thumb_url"]})
            for r in rows:
                r["images"] = img_map.get(r["id"], [])
    return {"listings": rows}


@router.get("/my/favorites")
def my_favorites(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.fetchall(
            """SELECT l.*, c.slug AS category_slug, c.name_en AS category_name_en, c.name_ar AS category_name_ar,
                      u.full_name AS seller_name, u.account_type AS seller_account_type, u.is_verified AS seller_verified
               FROM favorites f
               JOIN listings l ON l.id = f.listing_id
               JOIN categories c ON c.id = l.category_id
               JOIN users u ON u.id = l.user_id
               WHERE f.user_id = ? AND l.status = 'approved'
               ORDER BY f.created_at DESC""",
            (user["id"],),
        )
        hydrated = _hydrate_listings(db, rows, user["id"])
    return {"listings": hydrated}


@router.get("/seller/{seller_id}")
def seller_profile(seller_id: int, user: Optional[dict] = Depends(get_optional_user)):
    with get_db() as db:
        seller = db.fetchone(
            """SELECT id, full_name, email, phone, account_type, avatar_url, bio, location,
                      profile_visible, show_phone_public, is_verified, created_at
               FROM users WHERE id = ? AND status = 'active'""",
            (seller_id,),
        )
        if not seller:
            raise HTTPException(status_code=404, detail="Seller profile not found.")

        is_owner = bool(user and user["id"] == seller_id)
        is_admin = bool(user and user["role"] in ("admin", "super_admin"))
        if not seller["profile_visible"] and not (is_owner or is_admin):
            raise HTTPException(status_code=404, detail="Seller profile not found.")

        if not seller["show_phone_public"] and not (is_owner or is_admin):
            seller["phone"] = ""

        rows = db.fetchall(
            """SELECT l.*, c.slug AS category_slug, c.name_en AS category_name_en, c.name_ar AS category_name_ar
               FROM listings l
               JOIN categories c ON c.id = l.category_id
               WHERE l.user_id = ? AND l.status = 'approved'
               ORDER BY l.created_at DESC""",
            (seller_id,),
        )
        hydrated = _hydrate_listings(db, rows, user["id"] if user else None)

    return {"seller": seller, "listings": hydrated}


@router.get("/{listing_id}")
def get_listing_detail(listing_id: int, request: Request, user: Optional[dict] = Depends(get_optional_user)):
    with get_db() as db:
        row = db.fetchone(
            """SELECT l.*,
                      c.slug AS category_slug, c.name_en AS category_name_en, c.name_ar AS category_name_ar,
                      sc.slug AS subcategory_slug, sc.name_en AS subcategory_name_en, sc.name_ar AS subcategory_name_ar,
                      u.full_name AS seller_name, u.account_type AS seller_account_type, u.is_verified AS seller_verified,
                      u.avatar_url AS seller_avatar, u.bio AS seller_bio, u.location AS seller_location, u.created_at AS seller_joined
               FROM listings l
               JOIN categories c ON c.id = l.category_id
               LEFT JOIN subcategories sc ON sc.id = l.subcategory_id
               JOIN users u ON u.id = l.user_id
               WHERE l.id = ?""",
            (listing_id,),
        )
        if not row or row["status"] == "removed":
            raise HTTPException(status_code=404, detail="Advertisement not found.")

        is_owner = bool(user and user["id"] == row["user_id"])
        is_admin = bool(user and user["role"] in ("admin", "super_admin"))
        if row["status"] != "approved" and not (is_owner or is_admin):
            raise HTTPException(status_code=404, detail="Advertisement is not publicly available.")

        # Increment views for non-owner public views
        if not is_owner:
            db.execute("UPDATE listings SET views_count = views_count + 1 WHERE id = ?", (listing_id,))
            row["views_count"] += 1
            ua = (request.headers.get("user-agent") or "").lower()
            device = "mobile" if any(k in ua for k in ("iphone", "android", "mobile")) else "desktop"
            db.execute(
                "INSERT INTO page_views (path, listing_id, device_type, source, user_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (f"/listing/{listing_id}", listing_id, device, "direct", user["id"] if user else None, utc_now()),
            )

        hydrated = _hydrate_listings(db, [row], user["id"] if user else None)[0]

        other_ads = db.fetchall(
            """SELECT l.*, c.slug AS category_slug, c.name_en AS category_name_en, c.name_ar AS category_name_ar
               FROM listings l
               JOIN categories c ON c.id = l.category_id
               WHERE l.user_id = ? AND l.id != ? AND l.status = 'approved'
               ORDER BY l.created_at DESC LIMIT 4""",
            (row["user_id"], listing_id),
        )
        other_hydrated = _hydrate_listings(db, other_ads, user["id"] if user else None)

    return {"listing": hydrated, "other_from_seller": other_hydrated}


@router.post("", dependencies=[Depends(rate_limit("create_ad", 15, 60))])
def create_listing(payload: ListingCreateRequest, request: Request, user: dict = Depends(get_current_user)):
    if len(payload.images) > MAX_IMAGES_PER_LISTING:
        raise HTTPException(status_code=400, detail=f"Maximum {MAX_IMAGES_PER_LISTING} images allowed per advertisement.")

    title = sanitize_text(payload.title)
    description = sanitize_text(payload.description)

    is_prohibited, is_suspicious, mod_reason = check_listing_safety(title, description)
    if is_prohibited:
        raise HTTPException(status_code=400, detail=mod_reason)

    now = utc_now()
    with get_db() as db:
        cat = db.fetchone("SELECT id, is_active FROM categories WHERE id = ?", (payload.category_id,))
        if not cat or not cat["is_active"]:
            raise HTTPException(status_code=400, detail="Selected category is not available.")

        settings = {r["key"]: r["value"] for r in db.fetchall("SELECT key, value FROM platform_settings")}
        dup_enabled = settings.get("duplicate_check_enabled", "true") == "true"
        if not payload.save_as_draft and dup_enabled and is_duplicate_listing(db, user["id"], title, payload.category_id):
            raise HTTPException(status_code=409, detail="You already have an active advertisement with this exact title in this category.")

        expiry_days = int(settings.get("ad_expiry_days", "30") or 30)
        expires_at = (datetime.now(timezone.utc) + timedelta(days=expiry_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

        if payload.save_as_draft:
            status_val = "draft"
        elif is_suspicious or settings.get("moderation_mode", "auto_approve") == "manual_review":
            status_val = "pending"
        else:
            status_val = "approved"

        listing_id = db.insert_and_get_id(
            """INSERT INTO listings (
                 user_id, category_id, subcategory_id, title, slug, description, price_bhd, price_negotiable,
                 location, condition, contact_phone, contact_email, contact_whatsapp,
                 show_phone, show_email, show_whatsapp, status, is_featured, is_suspicious,
                 views_count, favorites_count, expires_at, created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 0, 0, ?, ?, ?)""",
            (
                user["id"],
                payload.category_id,
                payload.subcategory_id,
                title,
                _slugify(title),
                description,
                payload.price_bhd,
                1 if payload.price_negotiable else 0,
                sanitize_text(payload.location) or "manama",
                sanitize_text(payload.condition),
                sanitize_text(payload.contact_phone or user["phone"]),
                sanitize_text(payload.contact_email or user["email"]),
                sanitize_text(payload.contact_whatsapp),
                1 if payload.show_phone else 0,
                1 if payload.show_email else 0,
                1 if payload.show_whatsapp else 0,
                status_val,
                1 if is_suspicious else 0,
                expires_at,
                now,
                now,
            ),
        )

        for idx, img in enumerate(payload.images):
            db.execute(
                "INSERT INTO listing_images (listing_id, url, thumb_url, sort_order, created_at) VALUES (?, ?, ?, ?, ?)",
                (listing_id, img.url, img.thumb_url, idx, now),
            )

        if status_val in ("approved", "pending"):
            create_notification(
                db,
                user["id"],
                "listing",
                "Advertisement Submitted" if status_val == "pending" else "Advertisement Published",
                "تم استلام إعلانك" if status_val == "pending" else "تم نشر إعلانك",
                f"Your advertisement '{title}' is now {status_val}.",
                f"إعلانك '{title}' أصبح الآن بحالة: {status_val}.",
                link=f"/#listing/{listing_id}",
                email_to=user["email"],
            )
        if status_val == "approved":
            notify_saved_search_matches(db, listing_id)
        log_audit(db, user, f"listing.create.{status_val}", "listing", str(listing_id), title, request.client.host if request.client else "")

    return {"id": listing_id, "status": status_val, "is_suspicious": is_suspicious}


@router.put("/{listing_id}")
def update_listing(listing_id: int, payload: ListingUpdateRequest, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.fetchone("SELECT * FROM listings WHERE id = ?", (listing_id,))
        if not row or row["status"] == "removed":
            raise HTTPException(status_code=404, detail="Advertisement not found.")
        if row["user_id"] != user["id"] and user["role"] not in ("admin", "super_admin"):
            raise HTTPException(status_code=403, detail="Not authorized to edit this advertisement.")

        new_title = sanitize_text(payload.title) if payload.title is not None else row["title"]
        new_desc = sanitize_text(payload.description) if payload.description is not None else row["description"]
        is_prohibited, is_suspicious, mod_reason = check_listing_safety(new_title, new_desc)
        if is_prohibited:
            raise HTTPException(status_code=400, detail=mod_reason)

        db.execute(
            """UPDATE listings SET
                 category_id = ?, subcategory_id = ?, title = ?, slug = ?, description = ?,
                 price_bhd = ?, price_negotiable = ?, location = ?, condition = ?,
                 contact_phone = ?, contact_email = ?, contact_whatsapp = ?,
                 show_phone = ?, show_email = ?, show_whatsapp = ?,
                 is_suspicious = ?, updated_at = ?
               WHERE id = ?""",
            (
                payload.category_id if payload.category_id is not None else row["category_id"],
                payload.subcategory_id if payload.subcategory_id is not None else row["subcategory_id"],
                new_title,
                _slugify(new_title),
                new_desc,
                payload.price_bhd if payload.price_bhd is not None else row["price_bhd"],
                (1 if payload.price_negotiable else 0) if payload.price_negotiable is not None else row["price_negotiable"],
                sanitize_text(payload.location) if payload.location is not None else row["location"],
                sanitize_text(payload.condition) if payload.condition is not None else row["condition"],
                sanitize_text(payload.contact_phone) if payload.contact_phone is not None else row["contact_phone"],
                sanitize_text(payload.contact_email) if payload.contact_email is not None else row["contact_email"],
                sanitize_text(payload.contact_whatsapp) if payload.contact_whatsapp is not None else row["contact_whatsapp"],
                (1 if payload.show_phone else 0) if payload.show_phone is not None else row["show_phone"],
                (1 if payload.show_email else 0) if payload.show_email is not None else row["show_email"],
                (1 if payload.show_whatsapp else 0) if payload.show_whatsapp is not None else row["show_whatsapp"],
                1 if is_suspicious else row["is_suspicious"],
                utc_now(),
                listing_id,
            ),
        )

        if payload.images is not None:
            if len(payload.images) > MAX_IMAGES_PER_LISTING:
                raise HTTPException(status_code=400, detail=f"Maximum {MAX_IMAGES_PER_LISTING} images allowed.")
            db.execute("DELETE FROM listing_images WHERE listing_id = ?", (listing_id,))
            now = utc_now()
            for idx, img in enumerate(payload.images):
                db.execute(
                    "INSERT INTO listing_images (listing_id, url, thumb_url, sort_order, created_at) VALUES (?, ?, ?, ?, ?)",
                    (listing_id, img.url, img.thumb_url, idx, now),
                )

    return {"id": listing_id, "updated": True}


@router.post("/{listing_id}/status")
def change_listing_status(listing_id: int, action: str = Query(...), user: dict = Depends(get_current_user)):
    allowed = {"pause": "paused", "resume": "approved", "sold": "sold", "publish": "approved", "renew": "approved"}
    if action not in allowed:
        raise HTTPException(status_code=400, detail="Invalid status action.")

    with get_db() as db:
        row = db.fetchone("SELECT * FROM listings WHERE id = ?", (listing_id,))
        if not row or row["status"] == "removed":
            raise HTTPException(status_code=404, detail="Advertisement not found.")
        if row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Not authorized.")

        new_status = allowed[action]
        now = utc_now()
        if action == "renew":
            settings = {r["key"]: r["value"] for r in db.fetchall("SELECT key, value FROM platform_settings")}
            expiry_days = int(settings.get("ad_expiry_days", "30") or 30)
            new_exp = (datetime.now(timezone.utc) + timedelta(days=expiry_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            db.execute("UPDATE listings SET status = ?, expires_at = ?, updated_at = ?, created_at = ? WHERE id = ?", (new_status, new_exp, now, now, listing_id))
        else:
            db.execute("UPDATE listings SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, listing_id))

    return {"id": listing_id, "status": new_status}


@router.delete("/{listing_id}")
def delete_listing(listing_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        row = db.fetchone("SELECT id, user_id FROM listings WHERE id = ?", (listing_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Advertisement not found.")
        if row["user_id"] != user["id"] and user["role"] not in ("admin", "super_admin"):
            raise HTTPException(status_code=403, detail="Not authorized.")
        db.execute("UPDATE listings SET status = 'removed', updated_at = ? WHERE id = ?", (utc_now(), listing_id))
    return {"deleted": True}


@router.post("/{listing_id}/favorite")
def toggle_favorite(listing_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        listing = db.fetchone("SELECT id FROM listings WHERE id = ? AND status = 'approved'", (listing_id,))
        if not listing:
            raise HTTPException(status_code=404, detail="Advertisement not found.")
        existing = db.fetchone("SELECT id FROM favorites WHERE user_id = ? AND listing_id = ?", (user["id"], listing_id))
        if existing:
            db.execute("DELETE FROM favorites WHERE id = ?", (existing["id"],))
            db.execute("UPDATE listings SET favorites_count = MAX(0, favorites_count - 1) WHERE id = ?", (listing_id,))
            return {"favorited": False}
        else:
            db.execute("INSERT INTO favorites (user_id, listing_id, created_at) VALUES (?, ?, ?)", (user["id"], listing_id, utc_now()))
            db.execute("UPDATE listings SET favorites_count = favorites_count + 1 WHERE id = ?", (listing_id,))
            return {"favorited": True}


@router.post("/{listing_id}/report", dependencies=[Depends(rate_limit("report", 10, 60))])
def report_listing(listing_id: int, payload: ReportRequest, user: Optional[dict] = Depends(get_optional_user)):
    with get_db() as db:
        listing = db.fetchone("SELECT id, user_id FROM listings WHERE id = ?", (listing_id,))
        if not listing:
            raise HTTPException(status_code=404, detail="Advertisement not found.")
        report_id = db.insert_and_get_id(
            """INSERT INTO reports (reporter_id, listing_id, reported_user_id, reason, details, status, created_at)
               VALUES (?, ?, ?, ?, ?, 'open', ?)""",
            (user["id"] if user else None, listing_id, listing["user_id"], sanitize_text(payload.reason), sanitize_text(payload.details), utc_now()),
        )
    return {"report_id": report_id, "message": "Thank you. Our moderation team will review this report."}
