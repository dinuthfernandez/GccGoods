"""GCC FIND GOODS — Main FastAPI Application."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import APP_BASE_URL, APP_NAME, UPLOAD_DIR
from app.database import get_db, init_db
from app.routers import admin, auth, categories, listings, messages, searches

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title=APP_NAME, version="1.0.0", docs_url="/api/docs", redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(listings.router)
app.include_router(messages.router)
app.include_router(searches.router)
app.include_router(admin.router)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/healthz")
def health_check():
    return {"status": "ok", "service": APP_NAME}


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt():
    return f"User-agent: *\nAllow: /\nDisallow: /api/admin/\nSitemap: {APP_BASE_URL}/sitemap.xml\n"


@app.get("/sitemap.xml")
def sitemap_xml():
    urls = [f"{APP_BASE_URL}/"]
    with get_db() as db:
        cats = db.fetchall("SELECT slug FROM categories WHERE is_active = 1")
        for c in cats:
            urls.append(f"{APP_BASE_URL}/#search?category={c['slug']}")
        ads = db.fetchall("SELECT id, updated_at FROM listings WHERE status = 'approved' ORDER BY id DESC LIMIT 500")
        for a in ads:
            urls.append(f"{APP_BASE_URL}/#listing/{a['id']}")

    items = "".join(f"<url><loc>{u}</loc><changefreq>daily</changefreq></url>" for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
    return Response(content=xml, media_type="application/xml")


@app.get("/", response_class=HTMLResponse)
@app.get("/{full_path:path}", response_class=HTMLResponse)
def serve_spa(request: Request, full_path: str = ""):
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>GCC FIND GOODS</h1>", status_code=200)
