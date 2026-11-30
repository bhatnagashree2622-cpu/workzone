# WORKZONE - Installation Guide

## Prerequisites

- Python 3.12+
- Flutter 3.10+ (for the supervisor mobile app)
- A Supabase project account (https://supabase.com)
- pip

## Step 1 — Configure environment

Copy the example environment file:

```
cp .env.example .env
```

Edit `.env` and fill in your Supabase credentials:

```
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key
APP_SECRET_KEY=change-me-in-production
APP_BASE_URL=http://localhost:5000
COMPANY_TIMEZONE=Asia/Kolkata
COMPANY_CURRENCY=INR
```

> The service-role key is secret. Never commit `.env` or share it.

## Step 2 — Install Python dependencies

```
pip install -r requirements.txt
```

## Step 3 — Initialize the database

Run the initial schema in your Supabase project's SQL editor:

```
supabase/migrations/001_initial_schema.sql
```

This creates all 26 tables, indexes, RLS policies, storage buckets, and enables Realtime.

## Step 4 — Provision demo accounts

Start the admin website:

```
python app.py
```

Then provision the development/demo accounts:

```
curl -X POST http://localhost:5000/auth/provision-demo
```

This creates:
- Company: WORKZONE Solutions Pvt. Ltd.
- Admin user: admin@123.com / admin123
- Supervisor user: super@123.com / super123

## Step 5 — Run the admin website

```
python app.py
```

Open http://localhost:5000 and log in with admin@123.com / admin123.

## Step 6 — Run the supervisor Flutter app

1. Edit `supervisor_app/lib/services/supabase_service.dart` with your Supabase URL and anon key.
2. 
```
cd supervisor_app
flutter pub get
flutter run
```

Deploy to an Android emulator or device.

## Production notes

- Set `FLASK_ENV=production` and use a production WSGI server (gunicorn).
- Rotate `APP_SECRET_KEY` and `SUPABASE_SERVICE_ROLE_KEY`.
- Enable email confirmation and strong password policies in Supabase Auth.
- Restrict storage buckets to authenticated users with signed URLs.
