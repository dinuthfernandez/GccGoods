"""In-app buyer-seller messaging routes."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.database import get_db, utc_now
from app.security import get_current_user

router = APIRouter(prefix="/api/messages", tags=["messages"])


class ConversationCreateRequest(BaseModel):
    listing_id: int


class MessageCreateRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)


def _participant(db, conversation_id: int, user_id: int):
    conversation = db.fetchone(
        "SELECT * FROM conversations WHERE id = ?",
        (conversation_id,),
    )
    if not conversation or user_id not in (conversation["buyer_id"], conversation["seller_id"]):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.post("/conversations")
def create_conversation(payload: ConversationCreateRequest, user: dict = Depends(get_current_user)):
    with get_db() as db:
        listing = db.fetchone(
            "SELECT id, user_id FROM listings WHERE id = ? AND status = 'approved'",
            (payload.listing_id,),
        )
        if not listing:
            raise HTTPException(status_code=404, detail="Advertisement not found.")
        if listing["user_id"] == user["id"]:
            raise HTTPException(status_code=400, detail="You cannot start a conversation with yourself.")

        conversation = db.fetchone(
            "SELECT id FROM conversations WHERE listing_id = ? AND buyer_id = ? AND seller_id = ?",
            (payload.listing_id, user["id"], listing["user_id"]),
        )
        if conversation:
            return {"conversation_id": conversation["id"], "created": False}

        now = utc_now()
        conversation_id = db.insert_and_get_id(
            """INSERT INTO conversations (listing_id, buyer_id, seller_id, created_at, updated_at, last_message_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (payload.listing_id, user["id"], listing["user_id"], now, now, ""),
        )
    return {"conversation_id": conversation_id, "created": True}


@router.get("/conversations")
def list_conversations(user: dict = Depends(get_current_user)):
    with get_db() as db:
        rows = db.fetchall(
            """SELECT c.*,
                      l.title AS listing_title,
                      buyer.full_name AS buyer_name,
                      seller.full_name AS seller_name,
                      (SELECT m.body FROM messages m WHERE m.conversation_id = c.id ORDER BY m.created_at DESC, m.id DESC LIMIT 1) AS last_message,
                      (SELECT m.created_at FROM messages m WHERE m.conversation_id = c.id ORDER BY m.created_at DESC, m.id DESC LIMIT 1) AS last_message_at
               FROM conversations c
               JOIN listings l ON l.id = c.listing_id
               JOIN users buyer ON buyer.id = c.buyer_id
               JOIN users seller ON seller.id = c.seller_id
               WHERE c.buyer_id = ? OR c.seller_id = ?
               ORDER BY c.updated_at DESC""",
            (user["id"], user["id"]),
        )
        for row in rows:
            row["other_user_name"] = row["seller_name"] if row["buyer_id"] == user["id"] else row["buyer_name"]
    return {"conversations": rows}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: dict = Depends(get_current_user)):
    with get_db() as db:
        conversation = _participant(db, conversation_id, user["id"])
        listing = db.fetchone("SELECT id, title FROM listings WHERE id = ?", (conversation["listing_id"],))
        messages = db.fetchall(
            """SELECT m.*, u.full_name AS sender_name
               FROM messages m JOIN users u ON u.id = m.sender_id
               WHERE m.conversation_id = ?
               ORDER BY m.created_at ASC, m.id ASC""",
            (conversation_id,),
        )
        db.execute(
            "UPDATE messages SET is_read = 1 WHERE conversation_id = ? AND sender_id != ?",
            (conversation_id, user["id"]),
        )
    return {"conversation": conversation, "listing": listing, "messages": messages}


@router.post("/conversations/{conversation_id}/messages")
def send_message(conversation_id: int, payload: MessageCreateRequest, user: dict = Depends(get_current_user)):
    now = utc_now()
    with get_db() as db:
        _participant(db, conversation_id, user["id"])
        db.execute(
            "INSERT INTO messages (conversation_id, sender_id, body, is_read, created_at) VALUES (?, ?, ?, 0, ?)",
            (conversation_id, user["id"], payload.body.strip(), now),
        )
        db.execute(
            "UPDATE conversations SET updated_at = ?, last_message_at = ? WHERE id = ?",
            (now, now, conversation_id),
        )
    return {"sent": True}
