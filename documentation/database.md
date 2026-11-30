# WORKZONE - Database Schema

All 26 normalized PostgreSQL tables live in a single Supabase project shared by the Admin website and Supervisor Flutter app.

## Tables

| # | Table | Purpose |
|---|-------|---------|
| 1 | companies | Company profile, branding, currency, timezone |
| 2 | departments | Departments |
| 3 | shifts | Work shifts (day/night, overnight) |
| 4 | profiles | Supabase Auth user extensions (role: admin/supervisor) |
| 5 | admin_users | Admin permissions |
| 6 | supervisors | Field supervisor records |
| 7 | employees | Employee master data |
| 8 | employee_documents | Uploaded employee identity/address documents |
| 9 | work_assignments | Work assignments created by admins |
| 10 | work_assignment_employees | Many-to-many work-to-employee mapping |
| 11 | work_documents | Documents attached to work assignments |
| 12 | attendance_sessions | Paired login/logout sessions |
| 13 | attendance_events | Raw login/logout events (immutable) |
| 14 | attendance_adjustments | Admin correction log |
| 15 | biometric_verifications | Biometric verification metadata |
| 16 | work_progress_updates | Supervisor progress updates |
| 17 | daily_work_conditions | Daily work condition reports |
| 18 | work_condition_photos | Photos attached to condition reports |
| 19 | salary_rates | Hourly/daily salary rates per employee |
| 20 | salary_bills | Generated salary bills |
| 21 | salary_bill_items | Bill line-item breakdown |
| 22 | salary_payments | Recorded payments |
| 23 | employee_reports | Generated employee reports |
| 24 | notifications | In-app notifications |
| 25 | audit_logs | Audit trail |
| 26 | company_settings | Configurable company settings |

## Keys & Constraints

- UUID primary keys on all tables.
- Foreign keys with `ON DELETE CASCADE` / `SET NULL`.
- Unique constraints: `companies`, `employees.employee_id`, `supervisors.supervisor_id`, `work_assignments.work_id`, `salary_bills.bill_number`, `employee_reports.report_id`, `work_assignment_employees(work_id, employee_id)`.
- Indexes on foreign keys and frequently-filtered columns (employee, status, date, work_id).
- `created_at` / `updated_at` (timestamptz) with auto-update trigger on all tables.
- Default timezone: `Asia/Kolkata`. Default currency: `INR`.

## Row Level Security (RLS)

All tables have RLS enabled. Key policies:

- **admin** (`profiles.role = 'admin'`): full CRUD on records in their company.
- **supervisor**: can only read/manage employees, work assignments, attendance events, daily conditions linked to their assigned supervisors/employees; cannot edit employee personal data, work info, timestamps, or salary.
- Attendance `INSERT` for `login`/`logout` events is restricted to the supervisor's own records.
- `attendance_adjustments` is admin-only.

## Storage Buckets (private)

- company-assets, employee-photos, employee-documents, work-documents,
  attendance-photos, work-condition-photos, generated-reports, salary-bills

Files are accessed via signed URLs; identity documents are never public.

## Realtime

Enabled tables: `work_assignments`, `attendance_events`, `daily_work_conditions`, `work_progress_updates`, `notifications`, `employees`, `salary_bills`.

## Seed

Demo data is in `supabase/seed.sql`. Passwords are never stored in plain text; Supabase Auth handles authentication.
