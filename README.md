# BAHRAIN DEALS — Free Classifieds Platform

A minimalist, bilingual (Arabic RTL / English LTR), mobile-first classifieds platform for the Kingdom of Bahrain. Zero payment gateways or subscriptions — 100% free classifieds with direct buyer-seller contact (Phone, Email, WhatsApp) and a full Super Admin Control Panel.

## 1. Local Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: copy .env.example to .env and configure it.
# Without DATABASE_URL, the app uses local SQLite.

# Create your Super Admin account
python3 scripts/create_admin.py

# Run the server
python3 run.py
```

Open `http://localhost:8000` (and `http://localhost:8000/#admin-login` for the Super Admin Panel).

## 2. Supabase + Render Deployment Guide

### Step A: Set up Supabase Database
1. Create a new project on [Supabase](https://supabase.com).
2. In **SQL Editor**, run the files in `sql/` in numerical order, from `001` to `005`.
3. Go to **Project Settings → Database → Connection String (Session/Transaction Pooler)** and copy the `postgresql://...` URI.
4. *(Optional for persistent image uploads)* Create a **public** Storage Bucket named `listings-media` in Supabase Storage, and copy your `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.

The SQL enables row-level security without public API policies. The backend connects
using the database owner and enforces authorization; do not expose its database
credentials or service-role key to browsers. Local `.env` values are loaded
automatically, but existing environment variables take precedence. Never commit
`.env`, credential text files, or the local SQLite database.

### Step B: Deploy to Render
1. Push this folder to a GitHub repository.
2. In [Render](https://render.com), click **New → Blueprint** (or **New Web Service**) and connect the repo (`render.yaml` is already configured!).
3. Add the following Environment Variables in Render:
   - `DATABASE_URL` = your Supabase PostgreSQL URI
   - `APP_BASE_URL` = `https://your-service.onrender.com`
   - `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY` *(recommended so uploaded photos persist across Render deploys)*
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` *(optional for email notifications)*
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` *(optional for Google Login)*
4. After the first deploy, open Render **Shell** and run `python3 scripts/create_admin.py` to create your Super Admin login.

## 3. Running Automated Tests

```bash
python3 tests/test_bahrain_deals.py
```
