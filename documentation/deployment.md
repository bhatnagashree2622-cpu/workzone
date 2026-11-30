# WORKZONE - Deployment Guide

## Admin Website (Flask)

### Local development

```
pip install -r requirements.txt
cp .env.example .env   # configure Supabase credentials
python app.py
```

### Production

Use a production WSGI server (gunicorn):

```
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

Set environment variables:
```
export FLASK_ENV=production
export SUPABASE_URL=...
export SUPABASE_ANON_KEY=...
export SUPABASE_SERVICE_ROLE_KEY=...
export APP_SECRET_KEY=...
```

Never expose `SUPABASE_SERVICE_ROLE_KEY` to the client.

### Docker (optional)

Create a `Dockerfile`:

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV FLASK_ENV=production
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "app:app"]
```

## Supervisor Flutter App (Android APK)

1. Configure `lib/services/supabase_service.dart` with your Supabase URL and anon key.
2. Configure Android manifest permissions (camera, location, biometric, notifications) — already included.
3. Build APK:

```
cd supervisor_app
flutter pub get
flutter build apk --release
```

The APK is output at `build/app/outputs/flutter-apk/app-release.apk`.

Sign the APK for Play Store distribution:
```
flutter build apk --release --key-store /path/to/key.jks --key-alias alias --store-pass password --key-pass password
```

## Supabase Project Setup

1. Create a new Supabase project.
2. Run `supabase/migrations/001_initial_schema.sql` in the SQL editor.
3. Create the 8 private storage buckets (or they are created on first use).
4. Enable Realtime for the listed tables.
5. Provision admin and supervisor accounts via `/auth/provision-demo` or Supabase Auth UI.

## Environment Variables Summary

| Variable | Purpose |
|----------|---------|
| SUPABASE_URL | Supabase project URL |
| SUPABASE_ANON_KEY | Public anon key (client-safe) |
| SUPABASE_SERVICE_ROLE_KEY | Secret service role key (backend only) |
| APP_SECRET_KEY | Flask session secret |
| APP_BASE_URL | Application base URL |
| COMPANY_TIMEZONE | Default Asia/Kolkata |
| COMPANY_CURRENCY | Default INR |

## Security Checklist

- [ ] `.env` is in `.gitignore` and not committed.
- [ ] Service-role key is not in Flutter or frontend code.
- [ ] RLS policies enabled on all tables.
- [ ] Storage buckets are private with signed URLs.
- [ ] HTTPS used in production.
- [ ] Strong passwords; password reset enabled.
- [ ] Demo accounts disabled or password-forced-change in production.
