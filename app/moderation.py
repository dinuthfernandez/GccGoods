"""Trust, safety, prohibited item policy, spam, and duplicate listing detection."""
import re
from typing import Tuple

PROHIBITED_PATTERNS = [
    r"\b(firearm|handgun|rifle|ammunition|explosive|grenade|taser)\b",
    r"\b(cocaine|heroin|methamphetamine|cannabis|marijuana|weed|lsd|ecstasy)\b",
    r"\b(counterfeit|fake\s+rolex|replica\s+luxury|stolen\s+goods|skimmer)\b",
    r"\b(human\s+organ|escort\s+service|pornography|adult\s+service)\b",
    r"(سلاح\s*ناري|مخدرات|حشيش|كوكايين|بضاعة\s*مسروقة|عملات\s*مزورة)",
]

SUSPICIOUS_PATTERNS = [
    r"(wire\s+transfer\s+only|western\s+union\s+first|100%\s+guaranteed\s+crypto)",
    r"(t\.me/|whatsapp\s+me\s+for\s+bitcoin|earn\s+\$5000\s+daily)",
]


def check_listing_safety(title: str, description: str) -> Tuple[bool, bool, str]:
    """Returns (is_prohibited, is_suspicious, reason)."""
    combined = f"{title}\n{description}".lower()
    for pat in PROHIBITED_PATTERNS:
        if re.search(pat, combined, re.IGNORECASE):
            return True, True, "Listing violates GCC FIND GOODS prohibited items policy."

    for pat in SUSPICIOUS_PATTERNS:
        if re.search(pat, combined, re.IGNORECASE):
            return False, True, "Flagged for suspicious promotional or financial phrasing."

    # Excessive links or ALL-CAPS spam heuristic
    url_count = len(re.findall(r"https?://", combined))
    if url_count > 3:
        return False, True, "Excessive external links detected."

    return False, False, ""


def is_duplicate_listing(db, user_id: int, title: str, category_id: int) -> bool:
    norm_title = re.sub(r"\s+", " ", title.strip().lower())
    existing = db.fetchall(
        """SELECT id, title FROM listings
           WHERE user_id = ? AND category_id = ? AND status IN ('approved', 'pending')""",
        (user_id, category_id),
    )
    for row in existing:
        if re.sub(r"\s+", " ", row["title"].strip().lower()) == norm_title:
            return True
    return False
