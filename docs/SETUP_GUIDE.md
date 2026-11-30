# WORKZONE Setup Guide

## 1. Prerequisites
- Python 3.12+ (`pip install -r requirements.txt`)
- Flutter SDK 3.x (for the supervisor app)
- One Supabase project (shared by BOTH apps)

## 2. Database Setup (REQUIRED FIRST)
1. Open Supabase Dashboard → SQL Editor.
2. Paste the **entire** `supabase/workzone_complete_setup.sql` → Run.
   - Idempotent: safe to re-run; never deletes data.
   - Creates tables, indexes, non-recursive RLS, the atomic
     `create_work_assignment` RPC, views, realtime publication and the 8
     private storage buckets.
3. Verify the NOTICE output: `WORKZONE setup OK: ...`.

> The legacy files in `supabase/migrations/archive/` are historical only —
> do NOT apply them.

## 3. Auth Users
Create accounts in Supabase → Authentication, then ensure each user has a
matching `profiles` row (id = auth uid) and, for supervisors, that
`supervisors.profile_id` points to that profile. The demo provisioning
endpoint `POST /auth/provision-demo` does this automatically in development.

Demo accounts:
| App | Email | Password |
|---|---|---|
| Admin website | admin@123.com | admin123 |
| Supervisor app | super@123.com | super123 |

## 4. Admin Website
```powershell
copy .env.example .env    # fill SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, APP_SECRET_KEY
python app.py             # http://localhost:5000
```

## 5. Supervisor App (Android)
```powershell
cd supervisor_app
flutter pub get
flutter run   # or flutter run -d windows-emulator / chrome
```
Configure `lib/services/supabase_service.dart` with the SAME project URL +
anon key as the admin `.env` (never the service-role key).

## 6. End-to-End Smoke Test
1. Admin: create an employee and a supervisor.
2. Admin: Assign New Work → choose supervisor + employees → date/time/location/instructions → save.
3. Check the success message; verify in Supabase:
   - 1 row in `work_assignments` (status `assigned`)
   - N rows in `work_assignment_employees`
   - 1 row in `notifications` (user_id = supervisor profile id)
4. Supervisor app: log in → Upcoming Work shows the assignment → Work Details
   shows employees, schedule, location, instructions.
5. Edit the work's instructions on the website → the app updates live (Realtime).

## 7. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| App shows no work | `profiles` row missing / `supervisors.profile_id` NULL | Re-run the setup SQL; check §3 of the contract |
| `infinite recursion detected in policy for relation "profiles"` | Old recursive RLS policy still live | Run the full setup SQL (Section F rebuilds all policies) |
| Website says employees/supervisor invalid | Rows have `company_id = NULL` | Re-run the setup SQL seed/backfill; create records from the website UI |
| Uploads fail | Bucket missing | Setup SQL creates all 8 buckets |
| Realtime silent | Table not in publication | Setup SQL Section J adds all tables |
