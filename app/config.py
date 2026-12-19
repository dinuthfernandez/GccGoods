import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = os.getenv("SQLITE_DB_PATH", str(BASE_DIR / "bahrain_deals.db"))
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

APP_NAME = os.getenv("APP_NAME", "GCC FIND GOODS")
APP_ENV = os.getenv("APP_ENV", "development")
APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "dev-bahrain-deals-secret-key-change-in-prod-2026")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/")

# Supabase Storage (optional for cloud media on Render)
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
SUPABASE_STORAGE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET", "listings-media")

# Google OAuth (optional)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()

# SMTP Email (optional)
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()
SMTP_FROM = os.getenv("SMTP_FROM", "noreply@bahraindeals.bh").strip()

MAX_IMAGE_SIZE_BYTES = 8 * 1024 * 1024  # 8 MB per image
MAX_IMAGES_PER_LISTING = 8
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

BAHRAIN_LOCATIONS = [
    {"slug": "manama", "en": "Manama", "ar": "المنامة", "lat": 26.2235, "lng": 50.5876},
    {"slug": "juffair", "en": "Juffair", "ar": "الجفير", "lat": 26.2180, "lng": 50.6060},
    {"slug": "seef", "en": "Seef", "ar": "السيف", "lat": 26.2300, "lng": 50.5370},
    {"slug": "riffa", "en": "Riffa", "ar": "الرفاع", "lat": 26.1300, "lng": 50.5550},
    {"slug": "muharraq", "en": "Muharraq", "ar": "المحرق", "lat": 26.2570, "lng": 50.6110},
    {"slug": "isa-town", "en": "Isa Town", "ar": "مدينة عيسى", "lat": 26.1730, "lng": 50.5470},
    {"slug": "hamad-town", "en": "Hamad Town", "ar": "مدينة حمد", "lat": 26.1150, "lng": 50.5060},
    {"slug": "saar", "en": "Saar", "ar": "سار", "lat": 26.2020, "lng": 50.4820},
    {"slug": "budaiya", "en": "Budaiya", "ar": "البديع", "lat": 26.2110, "lng": 50.4500},
    {"slug": "amwaj-islands", "en": "Amwaj Islands", "ar": "جزر أمواج", "lat": 26.2850, "lng": 50.6590},
    {"slug": "diyar-al-muharraq", "en": "Diyar Al Muharraq", "ar": "ديار المحرق", "lat": 26.2750, "lng": 50.6260},
    {"slug": "sanad", "en": "Sanad", "ar": "سند", "lat": 26.1580, "lng": 50.5630},
    {"slug": "sitra", "en": "Sitra", "ar": "سترة", "lat": 26.1540, "lng": 50.6150},
    {"slug": "aali", "en": "A'ali", "ar": "عالي", "lat": 26.1900, "lng": 50.5300},
    {"slug": "zinj", "en": "Zinj", "ar": "الزنج", "lat": 26.2180, "lng": 50.5660},
    {"slug": "other", "en": "Other Locations", "ar": "مناطق أخرى"},
]
