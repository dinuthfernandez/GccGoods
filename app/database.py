import os
import sqlite3
import json
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import DB_PATH, DATABASE_URL

USE_POSTGRES = bool(DATABASE_URL and DATABASE_URL.startswith(("postgres://", "postgresql://")))

if USE_POSTGRES:
    import psycopg2
    import psycopg2.extras


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DBConnection:
    """Unified DB wrapper supporting SQLite locally and Supabase PostgreSQL on Render."""

    def __init__(self, conn: Any, is_pg: bool):
        self.conn = conn
        self.is_pg = is_pg

    def _prep(self, sql: str) -> str:
        if self.is_pg:
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params: tuple = ()) -> Any:
        q = self._prep(sql)
        if self.is_pg:
            cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(q, params)
            return cur
        return self.conn.execute(q, params)

    def fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]:
        cur = self.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self.execute(sql, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]

    def insert_and_get_id(self, sql: str, params: tuple = ()) -> int:
        if self.is_pg:
            q = self._prep(sql)
            if "RETURNING" not in q.upper():
                q = q.rstrip().rstrip(";") + " RETURNING id"
            cur = self.conn.cursor()
            cur.execute(q, params)
            return cur.fetchone()[0]
        cur = self.conn.execute(sql, params)
        return cur.lastrowid

    def commit(self):
        self.conn.commit()


@contextmanager
def get_db():
    if USE_POSTGRES:
        conn = psycopg2.connect(DATABASE_URL)
        db = DBConnection(conn, True)
        try:
            yield db
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    else:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        db = DBConnection(conn, False)
        try:
            yield db
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user', -- user | admin | super_admin
    account_type TEXT NOT NULL DEFAULT 'individual', -- individual | business
    avatar_url TEXT DEFAULT '',
    bio TEXT DEFAULT '',
    location TEXT DEFAULT 'manama',
    profile_visible INTEGER NOT NULL DEFAULT 1,
    show_phone_public INTEGER NOT NULL DEFAULT 1,
    is_verified INTEGER NOT NULL DEFAULT 0,
    email_verified INTEGER NOT NULL DEFAULT 0,
    email_verify_token TEXT DEFAULT '',
    password_reset_token TEXT DEFAULT '',
    password_reset_expires TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active', -- active | suspended | banned
    google_id TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_login_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name_en TEXT NOT NULL,
    name_ar TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT 'grid',
    description_en TEXT DEFAULT '',
    description_ar TEXT DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    is_restricted INTEGER NOT NULL DEFAULT 0,
    restriction_note_en TEXT DEFAULT '',
    restriction_note_ar TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subcategories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name_en TEXT NOT NULL,
    name_ar TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    UNIQUE(category_id, slug)
);

CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    subcategory_id INTEGER REFERENCES subcategories(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT NOT NULL,
    price_bhd REAL,
    price_negotiable INTEGER NOT NULL DEFAULT 0,
    location TEXT NOT NULL DEFAULT 'manama',
    condition TEXT DEFAULT '', -- new | used | refurbished | ''
    contact_phone TEXT DEFAULT '',
    contact_email TEXT DEFAULT '',
    contact_whatsapp TEXT DEFAULT '',
    show_phone INTEGER NOT NULL DEFAULT 1,
    show_email INTEGER NOT NULL DEFAULT 0,
    show_whatsapp INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'approved', -- draft | pending | approved | rejected | paused | sold | expired | removed
    is_featured INTEGER NOT NULL DEFAULT 0,
    is_suspicious INTEGER NOT NULL DEFAULT 0,
    rejection_reason TEXT DEFAULT '',
    views_count INTEGER NOT NULL DEFAULT 0,
    favorites_count INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_listings_status_created ON listings(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_listings_category ON listings(category_id, subcategory_id);
CREATE INDEX IF NOT EXISTS idx_listings_location ON listings(location);
CREATE INDEX IF NOT EXISTS idx_listings_user ON listings(user_id);
CREATE INDEX IF NOT EXISTS idx_listings_featured ON listings(is_featured, status);

CREATE TABLE IF NOT EXISTS listing_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    thumb_url TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, listing_id)
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    buyer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    seller_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_message_at TEXT DEFAULT '',
    UNIQUE(listing_id, buyer_id, seller_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    query TEXT DEFAULT '',
    category TEXT DEFAULT '',
    subcategory TEXT DEFAULT '',
    location TEXT DEFAULT '',
    condition TEXT DEFAULT '',
    min_price REAL,
    max_price REAL,
    sort TEXT DEFAULT 'newest',
    alert_enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    listing_id INTEGER REFERENCES listings(id) ON DELETE CASCADE,
    reported_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    reason TEXT NOT NULL,
    details TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open', -- open | investigating | resolved | dismissed
    admin_note TEXT DEFAULT '',
    resolved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type TEXT NOT NULL DEFAULT 'info',
    title_en TEXT NOT NULL,
    title_ar TEXT NOT NULL,
    body_en TEXT NOT NULL,
    body_ar TEXT NOT NULL,
    link TEXT DEFAULT '',
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS search_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    category_slug TEXT DEFAULT '',
    location TEXT DEFAULT '',
    results_count INTEGER NOT NULL DEFAULT 0,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS page_views (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    listing_id INTEGER REFERENCES listings(id) ON DELETE CASCADE,
    device_type TEXT DEFAULT 'desktop',
    source TEXT DEFAULT 'direct',
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title_en TEXT NOT NULL,
    title_ar TEXT NOT NULL,
    body_en TEXT NOT NULL,
    body_ar TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'info',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS static_pages (
    slug TEXT PRIMARY KEY,
    title_en TEXT NOT NULL,
    title_ar TEXT NOT NULL,
    content_en TEXT NOT NULL,
    content_ar TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS platform_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_email TEXT DEFAULT '',
    action TEXT NOT NULL,
    target_type TEXT DEFAULT '',
    target_id TEXT DEFAULT '',
    details TEXT DEFAULT '',
    ip_address TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
"""


SEED_CATEGORIES = [
    ("cars-vehicles", "Cars & Vehicles", "السيارات والمركبات", "car", 1, 0, [
        ("cars", "Cars", "سيارات"),
        ("motorcycles", "Motorcycles", "دراجات نارية"),
        ("commercial-vehicles", "Commercial Vehicles", "مركبات تجارية"),
        ("car-parts", "Car Parts", "قطع غيار السيارات"),
        ("accessories", "Accessories", "إكسسوارات السيارات"),
    ]),
    ("property-rent", "Property for Rent", "عقارات للإيجار", "building", 2, 0, [
        ("apartments-rent", "Apartments for Rent", "شقق للإيجار"),
        ("villas-rent", "Villas for Rent", "فلل للإيجار"),
        ("commercial-property", "Commercial Property", "عقارات تجارية"),
        ("rooms-rent", "Rooms for Rent", "غرف للإيجار"),
        ("shared-accommodation", "Shared Accommodation", "سكن مشترك"),
    ]),
    ("property-sale", "Property for Sale", "عقارات للبيع", "home", 3, 0, [
        ("apartments-sale", "Apartments for Sale", "شقق للبيع"),
        ("villas-sale", "Villas for Sale", "فلل للبيع"),
        ("commercial-sale", "Commercial Property", "عقارات تجارية للبيع"),
        ("land-plots", "Land & Plots", "أراضي للبيع"),
    ]),
    ("electronics-mobiles", "Electronics & Mobiles", "إلكترونيات وهواتف", "smartphone", 4, 0, [
        ("mobile-phones", "Mobile Phones", "هواتف ذكية"),
        ("laptops", "Laptops", "أجهزة لابتوب"),
        ("computers", "Computers", "أجهزة كمبيوتر"),
        ("tvs", "TVs", "تلفزيونات"),
        ("cameras", "Cameras", "كاميرات"),
        ("gaming", "Gaming", "ألعاب الفيديو"),
        ("accessories", "Accessories", "إكسسوارات"),
    ]),
    ("furniture-home", "Furniture & Home", "الأثاث والمنزل", "sofa", 5, 0, [
        ("living-room", "Living Room", "غرف المعيشة"),
        ("bedroom", "Bedroom", "غرف النوم"),
        ("dining", "Dining", "غرف الطعام"),
        ("office-furniture", "Office Furniture", "أثاث مكتبي"),
        ("decor", "Home Decor", "ديكور منزلي"),
    ]),
    ("jobs", "Jobs", "وظائف", "briefcase", 6, 0, [
        ("administration", "Administration", "إدارة"),
        ("engineering", "Engineering", "هندسة"),
        ("hospitality", "Hospitality", "ضيافة وفنادق"),
        ("sales", "Sales", "مبيعات"),
        ("it", "IT & Tech", "تقنية المعلومات"),
        ("healthcare", "Healthcare", "رعاية صحية"),
        ("education", "Education", "تعليم"),
        ("other-jobs", "Other Jobs", "وظائف أخرى"),
    ]),
    ("services", "Services", "الخدمات", "wrench", 7, 0, [
        ("home-maintenance", "Home Maintenance", "صيانة منزلية"),
        ("cleaning", "Cleaning", "تنظيف"),
        ("moving-delivery", "Moving & Delivery", "نقل وتوصيل"),
        ("it-design", "IT & Design", "تصميم وبرمجة"),
        ("tutoring", "Tutoring", "دروس خصوصية"),
        ("events", "Events & Catering", "حفلات ومناسبات"),
    ]),
    ("business-commercial", "Business & Commercial", "أعمال وتجارة", "store", 8, 0, [
        ("businesses-sale", "Businesses for Sale", "مشاريع للبيع"),
        ("equipment", "Commercial Equipment", "معدات تجارية"),
        ("wholesale", "Wholesale", "تجارة الجملة"),
    ]),
    ("fashion", "Fashion", "الأزياء والموضة", "shirt", 9, 0, [
        ("mens", "Men's Fashion", "أزياء رجالية"),
        ("womens", "Women's Fashion", "أزياء نسائية"),
        ("watches-jewelry", "Watches & Jewelry", "ساعات ومجوهرات"),
        ("bags-shoes", "Bags & Shoes", "حقائب وأحذية"),
    ]),
    ("home-appliances", "Home Appliances", "الأجهزة المنزلية", "refrigerator", 10, 0, [
        ("refrigerators", "Refrigerators", "ثلاجات"),
        ("washing-machines", "Washing Machines", "غسالات"),
        ("air-conditioners", "Air Conditioners", "مكيفات"),
        ("kitchen-appliances", "Kitchen Appliances", "أجهزة مطبخ"),
    ]),
    ("pets", "Pets", "الحيوانات الأليفة", "paw", 11, 0, [
        ("cats", "Cats", "قطط"),
        ("dogs", "Dogs", "كلاب"),
        ("birds", "Birds", "طيور"),
        ("fish", "Fish & Aquariums", "أسماك وأحواض"),
        ("pet-supplies", "Pet Supplies", "مستلزمات الحيوانات"),
    ]),
    ("community", "Community", "المجتمع", "users", 12, 0, [
        ("events", "Local Events", "فعاليات محلية"),
        ("lost-found", "Lost & Found", "مفقودات وموجودات"),
        ("volunteers", "Volunteers", "تطوع"),
    ]),
    ("education", "Education", "التعليم والتدريب", "book", 13, 0, [
        ("courses", "Courses & Workshops", "دورات تدريبية"),
        ("tutors", "Private Tutors", "مدرسون خصوصيون"),
        ("books", "Books & Materials", "كتب ومراجع"),
    ]),
    ("other-classifieds", "Other Classifieds", "إعلانات أخرى", "grid", 14, 0, [
        ("sports", "Sports & Outdoors", "رياضة"),
        ("baby-kids", "Baby & Kids", "مستلزمات الأطفال"),
        ("collectibles", "Collectibles", "مقتنيات"),
        ("misc", "Miscellaneous", "متنوع"),
    ]),
]

DEFAULT_SETTINGS = {
    "site_name": "GCC FIND GOODS",
    "site_name_ar": "جي سي سي فايند جودز",
    "accent_color": "#C8102E",
    "logo_url": "/static/favicon.svg",
    "hero_title_en": "Everything You Need. Right Here in Bahrain.",
    "hero_title_ar": "كل ما تحتاجه. هنا في البحرين.",
    "hero_subtitle_en": "Discover products, services, properties, jobs and opportunities from people across Bahrain.",
    "hero_subtitle_ar": "اكتشف المنتجات والخدمات والعقارات والوظائف والفرص من جميع أنحاء مملكة البحرين.",
    "ad_expiry_days": "30",
    "moderation_mode": "auto_approve",  # auto_approve | manual_review
    "duplicate_check_enabled": "true",
    "seo_title_en": "GCC FIND GOODS — Free Classifieds & Marketplace in Bahrain",
    "seo_title_ar": "جي سي سي فايند جودز — إعلانات مبوبة مجانية في البحرين",
    "seo_description_en": "Buy, sell, find jobs, rent property, and discover services across Bahrain for free.",
    "seo_description_ar": "بع واشترِ وابحث عن وظائف وعقارات وخدمات في البحرين مجاناً.",
    "default_language": "en",
    "contact_email": "support@bahraindeals.bh",
}

DEFAULT_STATIC_PAGES = [
    ("about", "About Us", "من نحن",
     "GCC FIND GOODS is Bahrain's modern, free classifieds platform designed to connect buyers, sellers, job seekers, and local businesses across the Kingdom with clarity, speed, and trust.",
     "جي سي سي فايند جودز هي منصة إعلانات مبوبة حديثة ومجانية في مملكة البحرين تهدف إلى ربط المشترين والبائعين والباحثين عن عمل والشركات المحلية بسهولة وسرعة وموثوقية."),
    ("terms", "Terms & Conditions", "الشروط والأحكام",
     "GCC FIND GOODS provides a free classifieds venue connecting users in Bahrain. We do not process payments or act as an intermediary in transactions. Users are solely responsible for verifying items, meeting safely, and complying with the laws of the Kingdom of Bahrain.",
     "توفر منصة جي سي سي فايند جودز مساحة مجانية للإعلانات المبوبة في البحرين. لا تتدخل المنصة في المعاملات المالية بين المستخدمين، ويتحمل المستخدمون مسؤولية التحقق من السلع والالتزام بقوانين مملكة البحرين."),
    ("privacy", "Privacy Policy", "سياسة الخصوصية",
     "We respect your privacy. Your email and phone number are only displayed publicly on listings if you explicitly choose to make them visible. We never sell personal data to third parties.",
     "نحن نحترم خصوصيتك. لا يتم عرض بريدك الإلكتروني أو رقم هاتفك للعامة إلا إذا اخترت إظهارها في إعدادات الإعلان. لن نبيع بياناتك الشخصية أبداً لأي طرف ثالث."),
    ("guidelines", "Community Guidelines", "إرشادات المجتمع",
     "Post accurate descriptions and real photos. Prohibited items—including weapons, illegal substances, counterfeit goods, and unlicensed regulated products—are strictly forbidden and will be removed immediately.",
     "احرص على نشر وصف دقيق وصور حقيقية. يُمنع منعاً باتاً نشر السلع المحظورة أو المقلدة أو غير القانونية، وسيتم حذف أي إعلان مخالف فوراً."),
    ("safety", "Safety Tips", "نصائح الأمان",
     "Meet in well-lit public places in Bahrain, inspect items thoroughly before paying, never send advance wire transfers to strangers, and report any suspicious listings immediately.",
     "احرص على اللقاء في أماكن عامة آمنة في البحرين، وافحص السلعة جيداً قبل الدفع، ولا تقم بتحويل أموال مسبقاً لأشخاص غير معروفين، وأبلغ عن أي إعلان مشبوه فوراً."),
    ("contact", "Contact Us", "اتصل بنا",
     "Have a question, feedback, or partnership inquiry? Reach our team at support@bahraindeals.bh.",
     "هل لديك استفسار أو ملاحظة؟ تواصل مع فريقنا عبر البريد الإلكتروني: support@bahraindeals.bh"),
]


def init_db():
    with get_db() as db:
        if db.is_pg:
            db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS profile_visible INTEGER NOT NULL DEFAULT 1")
            db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS show_phone_public INTEGER NOT NULL DEFAULT 1")
            db.execute(
                """CREATE TABLE IF NOT EXISTS conversations (
                    id BIGSERIAL PRIMARY KEY,
                    listing_id BIGINT NOT NULL,
                    buyer_id BIGINT NOT NULL,
                    seller_id BIGINT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_message_at TEXT DEFAULT '',
                    UNIQUE(listing_id, buyer_id, seller_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS messages (
                    id BIGSERIAL PRIMARY KEY,
                    conversation_id BIGINT NOT NULL,
                    sender_id BIGINT NOT NULL,
                    body TEXT NOT NULL,
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS saved_searches (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    name TEXT NOT NULL,
                    query TEXT DEFAULT '',
                    category TEXT DEFAULT '',
                    subcategory TEXT DEFAULT '',
                    location TEXT DEFAULT '',
                    condition TEXT DEFAULT '',
                    min_price REAL,
                    max_price REAL,
                    sort TEXT DEFAULT 'newest',
                    alert_enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
        else:
            db.conn.executescript(SQLITE_SCHEMA)
            columns = {row["name"] for row in db.fetchall("PRAGMA table_info(users)")}
            if "profile_visible" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN profile_visible INTEGER NOT NULL DEFAULT 1")
            if "show_phone_public" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN show_phone_public INTEGER NOT NULL DEFAULT 1")
        now = utc_now()

        # Seed categories if empty
        existing_cats = db.fetchone("SELECT COUNT(*) AS cnt FROM categories")
        if existing_cats and existing_cats["cnt"] == 0:
            for slug, name_en, name_ar, icon, sort_order, is_restricted, subs in SEED_CATEGORIES:
                cat_id = db.insert_and_get_id(
                    """INSERT INTO categories (slug, name_en, name_ar, icon, sort_order, is_active, is_restricted, created_at)
                       VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
                    (slug, name_en, name_ar, icon, sort_order, is_restricted, now),
                )
                for idx, (sub_slug, sub_en, sub_ar) in enumerate(subs, start=1):
                    db.execute(
                        """INSERT INTO subcategories (category_id, slug, name_en, name_ar, sort_order, is_active)
                           VALUES (?, ?, ?, ?, ?, 1)""",
                        (cat_id, sub_slug, sub_en, sub_ar, idx),
                    )

        # Seed default settings
        for key, value in DEFAULT_SETTINGS.items():
            existing = db.fetchone("SELECT key FROM platform_settings WHERE key = ?", (key,))
            if not existing:
                db.execute(
                    "INSERT INTO platform_settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, value, now),
                )

        # Seed static pages
        for slug, title_en, title_ar, content_en, content_ar in DEFAULT_STATIC_PAGES:
            existing = db.fetchone("SELECT slug FROM static_pages WHERE slug = ?", (slug,))
            if not existing:
                db.execute(
                    """INSERT INTO static_pages (slug, title_en, title_ar, content_en, content_ar, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (slug, title_en, title_ar, content_en, content_ar, now),
                )
