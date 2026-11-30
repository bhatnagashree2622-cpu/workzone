<<<<<<< HEAD
# WORKZONE

**Manage People. Monitor Work. Grow Together.**

Complete Workforce, Employee, Attendance, Salary & Field Management Software.

## Overview

WORKZONE is a complete integrated application consisting of:

1. **WORKZONE Admin** — a Python/Flask admin website (server-rendered HTML, Bootstrap 5, Chart.js).
2. **WORKZONE Supervisor** — a Flutter mobile application for field supervisors.
3. **One shared Supabase PostgreSQL database** — both apps connect to the same Supabase project.

Both applications use Supabase Authentication, Storage, Realtime, and Row Level Security (RLS).

## Technology Stack

| Layer | Technology |
|-------|------------|
| Admin backend | Python 3.12+, Flask |
| Admin frontend | HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js |
| Mobile app | Flutter, Dart |
| Database | Supabase PostgreSQL (Auth, Storage, Realtime, RLS) |
| PDF generation | ReportLab |
| Excel export | OpenPyXL |

## Project Structure

```
WORKZONE/
├── app.py                      # Flask entry point: python app.py
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variables template
├── .gitignore                  # Git ignore rules
├── README.md                   # This file
├── config/
│   └── settings.py             # Application configuration
├── backend/
│   ├── routes/
│   │   ├── auth.py             # Authentication (login, logout, profile, forgot/reset password)
│   │   ├── dashboard.py        # Dashboard KPIs and charts
│   │   ├── departments.py      # Department management
│   │   ├── employees.py        # Employee management
│   │   ├── work.py             # Work assignments (list, add, view, edit, active, completed, pending, locations)
│   │   ├── assignments.py      # Legacy work assignment routes
│   │   ├── attendance.py       # Attendance (list, dashboard, live, login, logout, history, exceptions)
│   │   ├── working_hours.py    # Working hours (list, daily, employee-wise, monthly, overtime)
│   │   ├── salary.py           # Salary management (dashboard, generate, view, history, payments, PDF)
│   │   ├── reports.py          # Reports (centre, attendance, work, supervisor, salary, generate, view, history)
│   │   ├── supervisors.py      # Supervisor management (list, add, edit, toggle, profile, activity)
│   │   ├── notifications.py    # Notification management
│   │   └── settings.py         # Company settings, general, attendance, salary, users, audit logs
│   └── services/
│       └── pdf_service.py      # PDF generation for salary bills and employee reports
├── templates/                  # Admin HTML templates
│   ├── auth/                   # Login, forgot password, reset password, profile
│   ├── components/             # Reusable UI components (sidebar, navbar, stat cards, etc.)
│   ├── dashboard/              # Dashboard
│   ├── departments/            # Department pages
│   ├── employees/              # Employee pages
│   ├── notifications/          # Notification centre
│   ├── reports/                # Report pages
│   ├── salary/                 # Salary pages
│   ├── settings/               # Settings pages
│   ├── supervisors/            # Supervisor pages
│   ├── work/                   # Work assignment pages
│   ├── attendance/             # Attendance pages
│   ├── working_hours/          # Working hours pages
│   └── errors/                 # 404, 500 error pages
├── static/
│   ├── css/workzone.css        # Premium enterprise design system
│   ├── js/workzone.js          # Custom JavaScript
│   └── images/                 # Images and icons
├── supervisor_app/             # Flutter mobile application
├── supabase/                   # SQL migrations, seed data
├── tests/                      # Pytest test suite
└── documentation/              # Setup and user guides
```

## Quick Start

### 1. Configure Supabase

1. Create a project at [supabase.com](https://supabase.com).
2. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
3. Fill in `.env`:
   - `SUPABASE_URL` — your Supabase project URL
   - `SUPABASE_ANON_KEY` — the public/anonym key
   - `SUPABASE_SERVICE_ROLE_KEY` — the secret service role key (backend only!)
   - `APP_SECRET_KEY` — a random secret for Flask sessions
4. Run the schema migration against your Supabase project (SQL Editor):
   ```
   supabase/migrations/001_initial_schema.sql
   ```
5. Provision the demo accounts (development only):
   - Start the app: `python app.py`
   - Visit: `http://localhost:5000/auth/provision-demo` (POST)
   - This creates companies, profiles, and Supabase Auth users.
   - Or create users manually in Supabase Authentication.

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the Admin Website

```bash
python app.py
```

Then open: `http://localhost:5000`

### 4. Demo Login Credentials

| App | Email | Password | Role |
|-----|-------|----------|------|
| Admin website | admin@123.com | admin123 | admin |
| Supervisor app | super@123.com | super123 | supervisor |

> These are development/demo credentials. Change them in production.

### 5. Run the Supervisor Flutter App

```bash
cd supervisor_app
flutter pub get
flutter run \
  --dart-define=SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co \
  --dart-define=SUPABASE_ANON_KEY=YOUR_ANON_PUBLIC_KEY
```

The Supabase URL and anon key are passed with `--dart-define` (PowerShell:
use `` ` `` continuations or a single line). They must be the same values as
`SUPABASE_URL` / `SUPABASE_ANON_KEY` in the Admin website's `.env`.
No credentials are stored in the Flutter source.

## Modules & Pages

### Authentication
- **Login** — `/auth/login` — Admin & Supervisor login with role-based access
- **Forgot Password** — `/auth/forgot-password` — Send reset link via Supabase Auth
- **Reset Password** — `/auth/reset-password` — Reset password with token
- **Change Password** — `/auth/change-password` — Change password for logged-in user
- **Profile** — `/auth/profile-page` — View and edit admin profile
- **Logout** — `/auth/logout` — Sign out

### Dashboard
- **Dashboard** — `/dashboard/` — 8 KPI cards, 4 charts, quick actions, recent activities

### Employee Management
- **Employee Directory** — `/employees/` — Search, filter, paginate, export Excel
- **Add Employee** — `/employees/add` — Complete registration form with documents
- **Employee Profile** — `/employees/<id>` — Tabs: Overview, Personal, Employment, Documents, Works, Attendance, Salary, Reports
- **Edit Employee** — `/employees/<id>/edit` — Update employee details
- **Toggle Status** — Activate/deactivate employees
- **Permanent Delete** — `/employees/<id>/delete` — Permanently delete an employee record and all related data (documents, attendance, works, salary, reports). Irreversible.

### Departments
- **Department List** — `/departments/` — List, search, filter, toggle active/inactive
- **Add Department** — `/departments/add`
- **Edit Department** — `/departments/<id>/edit`
- **Department Employees** — `/departments/<id>/employees`

### Work Management
- **All Works** — `/work/` — List, search, filter by status/supervisor
- **Assign New Work** — `/work/add` — Multi-employee selection, supervisor, attachments
- **Work Details** — `/work/<id>` — Overview, location, schedule, assigned employees, documents, progress, conditions
- **Edit Work** — `/work/<id>/edit`
- **Active Works** — `/work/active` — Ongoing assignments
- **Completed Works** — `/work/completed` — Finished assignments
- **Pending Works** — `/work/pending` — Not started, on hold, delayed
- **Work Locations** — `/work/locations` — All locations used

### Attendance Management
- **Attendance List** — `/attendance/` — Full attendance events with filters
- **Attendance Dashboard** — `/attendance/dashboard` — KPIs, daily trend, exceptions
- **Live Attendance** — `/attendance/live` — Recent events from supervisors
- **Login Records** — `/attendance/login-records` — Login-only records
- **Logout Records** — `/attendance/logout-records` — Logout-only records
- **Attendance Exceptions** — `/attendance/exceptions` — Missing login/logout, verification failures
- **Attendance Adjustment** — `/attendance/adjust` — Corrections with audit trail

### Working Hours
- **Working Hours List** — `/working-hours/` — Sessions with duration computation
- **Daily Working Hours** — `/working-hours/daily` — Per-day summary
- **Employee-wise Hours** — `/working-hours/employee-wise` — Per-employee breakdown
- **Monthly Hours** — `/working-hours/monthly` — Monthly summary by employee
- **Overtime** — `/working-hours/overtime` — Hours beyond threshold
- **Export Excel** — `/working-hours/export/excel`

### Salary Management
- **Salary Dashboard** — `/salary/dashboard` — Expense KPIs, paid vs pending, monthly trend
- **Generate Bill** — `/salary/generate` — Hourly/daily calculation with breakdown preview
- **Bill View** — `/salary/<id>` — Premium printable salary statement
- **Bill History** — `/salary/bill-history` — List, filter, export
- **Record Payment** — `/salary/<id>/record-payment`
- **Generate PDF** — `/salary/<id>/generate-pdf`
- **Download PDF** — `/salary/<id>/download-pdf`

### Reports
- **Report Centre** — `/reports/centre` — Category cards for all report types
- **Employee Report** — `/reports/generate` — Per-employee comprehensive report
- **Attendance Report** — `/reports/attendance` — Attendance summary by employee/period
- **Work Report** — `/reports/work` — Work assignments and completion
- **Supervisor Report** — `/reports/supervisor` — Supervisor activity summary
- **Salary Report** — `/reports/salary` — Salary bills and payment status
- **Report History** — `/reports/history` — Previously generated reports

### Supervisor Management
- **Supervisor Directory** — `/supervisors/` — List, search, filter, toggle status
- **Add Supervisor** — `/supervisors/add`
- **Edit Supervisor** — `/supervisors/<id>/edit`
- **Supervisor Profile** — `/supervisors/<id>/profile` — Overview, employees, works, activity
- **Supervisor Activities** — `/supervisors/activity` — Audit trail

### Notifications
- **Notification Centre** — `/notifications/` — Read/unread, mark all read, delete
- **Mark Read** — AJAX endpoint for individual notifications
- **Mark All Read** — AJAX endpoint
- **Unread Count** — AJAX endpoint for badge

### Settings
- **Company Profile** — `/settings/company` — Company details, logo, currency, timezone
- **General Settings** — `/settings/general` — Regional settings, working days, shifts
- **Attendance Settings** — `/settings/attendance-settings` — Rules, shifts, exceptions
- **Salary Settings** — `/settings/salary-settings` — Default rates, overtime rules
- **User Management** — `/settings/users` — Admin users, roles, permissions
- **Audit Logs** — `/settings/audit-logs` — Immutable system activity trail

## Supabase Schema

Core tables (shared by both apps):
- `companies` — Company information
- `profiles` — Supabase Auth user extensions
- `admin_users` — Admin user permissions
- `supervisors` — Field supervisor profiles
- `employees` — Employee records
- `departments` — Department definitions
- `employee_documents` — Employee document storage
- `work_assignments` — Work assignments
- `work_assignment_employees` — Work-employee mapping
- `work_documents` — Work-related documents
- `attendance_sessions` — Paired login/logout sessions
- `attendance_events` — Raw login/logout events
- `attendance_adjustments` — Immutable correction log
- `biometric_verifications` — Biometric verification metadata
- `work_progress_updates` — Supervisor progress updates
- `daily_work_conditions` — Daily condition reports
- `work_condition_photos` — Condition report photos
- `salary_rates` — Employee salary rates
- `salary_bills` — Generated salary bills
- `salary_bill_items` — Bill line items
- `salary_payments` — Payment records
- `employee_reports` — Generated reports
- `notifications` — System notifications
- `audit_logs` — Immutable audit trail
- `company_settings` — Company configuration
- `shifts` — Shift definitions

All tables have Row Level Security (RLS) policies and foreign key constraints.

## Security

- `SUPABASE_SERVICE_ROLE_KEY` must **never** be exposed to browser or Flutter app
- All business data protected by Supabase Row Level Security (RLS)
- Admin routes require `admin` role; supervisor routes require `supervisor` role
- Attendance records immutable after submission; corrections logged in `attendance_adjustments`
- Audit logs record all important actions
- Private Supabase Storage buckets for sensitive documents
- Signed URLs for secure file access

## Running Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

## End-to-End Workflows

1. Admin logs into the website
2. Admin registers an employee (saved to Supabase)
3. Admin creates a supervisor account
4. Admin assigns work to multiple employees
5. Work syncs to Supervisor app via Supabase Realtime
6. Supervisor records login attendance (camera + biometric)
7. Supervisor records logout attendance
8. Admin views attendance on dashboard
9. Admin calculates working hours
10. Supervisor submits daily work conditions with photos
11. Admin generates salary bill
12. Admin downloads/prints salary bill PDF
13. Admin generates employee reports
14. Notifications delivered via Supabase Realtime
15. Permission and RLS restrictions enforced

## License

Internal company use.
=======
# workzone
>>>>>>> 0526dbeef62c549554047971a5b1c7b007db685b
