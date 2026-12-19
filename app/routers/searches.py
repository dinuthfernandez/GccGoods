"""Saved searches and alert matching."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.database import get_db, utc_now
from app.mailer import create_notification
from app.security import get_current_user

router = APIRouter(prefix="/api/searches", tags=["searches"])


class SavedSearchCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    query: str = Field("", max_length=120)
    category: str = Field("", max_length=80)
    subcategory: str = Field("", max_length=80)
    location: str = Field("", max_length=60)
    condition: str = Field("", max_length=30)
    min_price: Optional[float] = Field(None, ge=0)
    max_price: Optional[float] = Field(None, ge=0)
    sort: str = Field("newest", max_length=30)
    alert_enabled: bool = True


class AlertUpdate(BaseModel):
    alert_enabled: bool


def notify_saved_search_matches(db, listing_id: int):
    listing = db.fetchone(
        """SELECT l.*, c.slug AS category_slug, sc.slug AS subcategory_slug
           FROM listings l
           JOIN categories c ON c.id = l.category_id
           LEFT JOIN subcategories sc ON sc.id = l.subcategory_id
           WHERE l.id = ? AND l.status = 'approved'""",
        (listing_id,),
    )
    if not listing:
        return

    searches = db.fetchall("SELECT * FROM saved_searches WHERE alert_enabled = 1")
    search_text = f"{listing['title']} {listing['description']}".lower()
    for search in searches:
        if search["user_id"] == listing["user_id"]:
            continue
        if search["query"] and search["query"].lower() not in search_text:
            continue
        if search["category"] and search["category"] != listing["category_slug"]:
            continue
        if search["subcategory"] and search["subcategory"] != listing["subcategory_slug"]:
            continue
        if search["location"] and search["location"] != listing["location"]:
            continue
        if search["condition"] and search["condition"] != listing["condition"]:
            continue
        if search["min_price"] is not None and (listing["price_bhd"] is None or listing["price_bhd"] < search["min_price"]):
            continue
        if search["max_price"] is not None and (listing["price_bhd"] is None or listing["price_bhd"] > search["max_price"]):
            continue

        create_notification(
            db,
            search["user_id"],
            "search_alert",
            "New match for your saved search",
            "إعلان جديد يطابق بحثك المحفوظ",
            f"New advertisement '{listing['title']}' matches your saved search '{search['name']}'.",
            f"الإعلان '{listing['title']}' يطابق بحثك المحفوظ '{search['name']}'.",
            link=f"/#listing/{listing_id}",
        )


@router.post("")
def create_saved_search(payload: SavedSearchCreate, user: dict = Depends(get_current_user)):
    now = utc_now()
    with get_db() as db:
        search_id = db.insert_and_get_id(
            """INSERT INTO saved_searches
               (user_id, name, query, category, subcategory, location, condition, min_price, max_price, sort, alert_enabled, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user["id"], payload.name.strip(), payload.query.strip(), payload.category.strip(),
                payload.subcategory.strip(), payload.location.strip(), payload.condition.strip(),
                payload.min_price, payload.max_price, payload.sort, 1 if payload.alert_enabled else 0, now, now,
            ),
        )
    return {"id": search_id, "created": True}


@router.get("")
def list_saved_searches(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.fetchall(
            "SELECT * FROM saved_searches WHERE user_id = ? ORDER BY created_at DESC",
            (user["id"],),
        )
    return {"searches": rows}


@router.post("/{search_id}/alerts")
def update_saved_search_alert(search_id: int, payload: AlertUpdate, user: dict = Depends(get_current_user)):
    with get_db() as db:
        search = db.fetchone("SELECT id FROM saved_searches WHERE id = ? AND user_id = ?", (search_id, user["id"]))
        if not search:
            raise HTTPException(status_code=404, detail="Saved search not found.")
        db.execute(
            "UPDATE saved_searches SET alert_enabled = ?, updated_at = ? WHERE id = ?",
            (1 if payload.alert_enabled else 0, utc_now(), search_id),
        )
    return {"alert_enabled": payload.alert_enabled}


@router.delete("/{search_id}")
def delete_saved_search(search_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        search = db.fetchone("SELECT id FROM saved_searches WHERE id = ? AND user_id = ?", (search_id, user["id"]))
        if not search:
            raise HTTPException(status_code=404, detail="Saved search not found.")
        db.execute("DELETE FROM saved_searches WHERE id = ?", (search_id,))
    return {"deleted": True}
