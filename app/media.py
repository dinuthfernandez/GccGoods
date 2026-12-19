"""Secure image upload processing: magic-byte validation, EXIF stripping, resizing, and optional Supabase Storage."""
import io
import uuid
from pathlib import Path
from typing import Tuple

import httpx
from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps

from app.config import (
    MAX_IMAGE_SIZE_BYTES,
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_STORAGE_BUCKET,
    SUPABASE_URL,
    UPLOAD_DIR,
)


def _upload_to_supabase(object_path: str, data: bytes, content_type: str = "image/webp") -> str:
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_STORAGE_BUCKET}/{object_path}"
    headers = {
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Content-Type": content_type,
        "x-upsert": "true",
    }
    resp = httpx.post(url, content=data, headers=headers, timeout=15.0)
    if resp.status_code not in (200, 201):
        raise HTTPException(status_code=502, detail="Cloud image storage upload failed.")
    return f"{SUPABASE_URL}/storage/v1/object/public/{SUPABASE_STORAGE_BUCKET}/{object_path}"


async def process_and_save_image(file: UploadFile, subfolder: str = "listings") -> Tuple[str, str]:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image file.")
    if len(raw) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds 8 MB maximum size.")

    try:
        img = Image.open(io.BytesIO(raw))
        img.verify()
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            bg.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image file. Supported: JPG, PNG, WebP.")

    # Full-size optimized image (max 1600px)
    full_img = img.copy()
    full_img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    full_buf = io.BytesIO()
    full_img.save(full_buf, format="WEBP", quality=84, method=4)
    full_bytes = full_buf.getvalue()

    # Thumbnail (max 480px)
    thumb_img = img.copy()
    thumb_img.thumbnail((480, 480), Image.Resampling.LANCZOS)
    thumb_buf = io.BytesIO()
    thumb_img.save(thumb_buf, format="WEBP", quality=78, method=4)
    thumb_bytes = thumb_buf.getvalue()

    file_id = uuid.uuid4().hex
    full_rel = f"{subfolder}/{file_id}.webp"
    thumb_rel = f"{subfolder}/{file_id}_thumb.webp"

    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        full_url = _upload_to_supabase(full_rel, full_bytes, "image/webp")
        thumb_url = _upload_to_supabase(thumb_rel, thumb_bytes, "image/webp")
        return full_url, thumb_url

    target_dir = UPLOAD_DIR / subfolder
    target_dir.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / full_rel).write_bytes(full_bytes)
    (UPLOAD_DIR / thumb_rel).write_bytes(thumb_bytes)
    return f"/uploads/{full_rel}", f"/uploads/{thumb_rel}"
