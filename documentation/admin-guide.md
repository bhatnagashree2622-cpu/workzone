# WORKZONE - Admin Guide

## Login

URL: `http://localhost:5000`

Demo credentials:
- Email: `admin@123.com`
- Password: `admin123`

## Navigation (collapsible sidebar)

Dashboard, Employee Management, Work Assignment, Assigned Work History, Attendance Management, Working Hours, Salary Management, Bill History, Employee Reports, Report History, Supervisor Management, Daily Work Updates, Notifications, Audit Logs, Company Settings, Logout.

## Dashboard

Real-time statistics computed from Supabase:
- Total / Active / Inactive Employees
- Total Supervisors
- Today's Assigned / Completed / Pending Work
- Present / Absent Employees
- Today's Working Hours
- Monthly Salary Expense
- Pending Salary Bills

Charts: monthly attendance, work status distribution, department-wise employee count.
Filters: Today / This week / This month / Custom date range.

## Employee Management

- Add Employee: full registration form with document upload (photo, ID proof, address proof, joining documents). PDF/JPG/PNG supported, stored in private Supabase Storage.
- Employee List: search, filters, pagination, activate/deactivate, Excel export.
- Employee Profile: personal details, employment info, documents, assigned works, attendance, salary bills.

## Work Assignment

- Assign Work: work details + searchable multi-employee selection.
- On Assign Work: validates fields, generates Work ID, saves to Supabase, uploads documents, records admin ID + server timestamp, creates supervisor notification, triggers realtime update.
- Assigned Work History: list with status (Draft, Assigned, In Progress, Completed, Cancelled, On Hold).
- Supervisors can view but not modify original assignments. Admin edits create audit history.

## Attendance Management

- Monitor login/logout events with photos, verification status, location.
- Admin corrections recorded in `attendance_adjustments` (original vs corrected value, reason, admin ID, timestamp).
- Exception management for failed biometric / missing logout.

## Working Hours

- Employee-wise working hours with filters (employee, department, supervisor, date range).
- Duration = validated logout − login; supports overnight shifts, multiple shifts, missing logout.
- Totals: daily, weekly, monthly, employee, department. Excel/PDF export.

## Salary Management

Option A — Hourly: Total Salary = Total Approved Hours × Hourly Rate.
Option B — Daily: Total Salary = Eligible Working Days × Daily Rate.

- Generate Salary Bill: calculation preview before generation, basic/overtime/allowances/bonus/deductions/advance/previous balance, final payable amount.
- Bill History: view, download PDF, print, record payment, view calculation breakdown.
- Prevents duplicate overlapping payroll periods.
- Premium company-branded PDF bills with logo, bill number, employee details, totals, authorized signature.

## Employee Reports

- Generate reports per employee over a date range (attendance, working hours, work performance, salary).
- Professional PDF preview with company branding, summary cards, charts, tables.
- Report History with download options.

## Company Settings

- Configure company name, tagline, logo, address, currency, timezone.
- Default credentials documented for development.

## Security

- Role-based authorization (admin vs supervisor) enforced via Supabase RLS and Flask backend.
- Audit log for important actions.
- Service-role key used only in protected backend code; never exposed to the browser.
