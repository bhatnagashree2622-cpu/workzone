# WORKZONE Database Contract

**Single source of truth:** `supabase/workzone_complete_setup.sql`
**Database:** Supabase PostgreSQL (ONE project shared by the Admin Website and the Supervisor App)

Both applications MUST read and write only the tables, columns and status values
defined here. The Python website and the Flutter app must never define divergent
schema expectations.

---

## 1. Identity Model (CRITICAL)

```
auth.users.id (Supabase Auth)
      │ 1:1  (profiles.id == auth.users.id)
      ▼
profiles.id ────────────► company_id (tenant scope)
      │
      ├── admin_users.profile_id   (role = admin)
      └── supervisors.profile_id   (role = supervisor)
                    │
                    ▼
             supervisors.id  ◄── work_assignments.supervisor_id
                    │
                    ▼
             employees.assigned_supervisor
```

**Rules:**
- A Supabase Auth user id is NOT automatically a supervisor id.
- To find the supervisor record of a logged-in user:
  `SELECT id FROM supervisors WHERE profile_id = auth.uid() AND account_status='active'`
- Never filter by supervisor name. Never store the auth uid in supervisor columns.
- `notifications.user_id` stores the recipient **profiles.id** (which equals the
  auth uid, but conceptually it is the profile id).

---

## 2. Canonical Status Values

| Domain | Values |
|---|---|
| Work status | `draft`, `assigned`, `in_progress`, `completed`, `pending`, `cancelled` (+ legacy `on_hold`) |
| Attendance status | `present`, `absent`, `leave`, `incomplete`, `exception` |
| Payment status | `unpaid`, `partially_paid`, `paid`, `cancelled` |
| Verification | `pending`, `verified`, `failed`, `exception` |
| Account/employment | `active`, `inactive`, `suspended` / `active`, `inactive`, `terminated`, `on_leave` |
| Priority | `low`, `medium`, `high`, `urgent` |

Visible-in-app rule: a work assignment appears in the supervisor app's active
lists only when `status IN ('assigned','in_progress')`. `draft` never appears in
the app. `cancelled` is excluded from all active lists.

---

## 3. Tables

Types abbreviated: `u` = uuid, `t` = text, `ts` = timestamptz, `d` = date, `n` = numeric, `i` = int, `b` = boolean.

### companies
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | default gen_random_uuid() |
| name | t | ✔ | |
| tagline, logo_path, address, city, state, pin_code, phone, email, website | t | – | |
| country | t | – | default `India` |
| currency | t | – | default `INR` |
| timezone | t | – | default `Asia/Kolkata` |
| is_active | b | – | default true |

### company_settings
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | ✔ | FK companies.id CASCADE |
| name, tagline, logo_path | t | – | |
| currency | t | – | default `INR` |
| timezone | t | – | default `Asia/Kolkata` |
| address…website | t | – | contact fields |

### departments
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| name | t | ✔ | UNIQUE(company_id, name) |
| description | t | – | |
| is_active | b | – | default true |

### shifts
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| name | t | ✔ | |
| start_time, end_time | time | ✔ | |
| break_minutes | i | – | default 0 |
| allows_overnight | b | – | default false |
| is_active | b | – | default true |

### profiles
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | **equals auth.users.id** |
| company_id | u | – | FK companies.id CASCADE |
| email | t | – | |
| full_name | t | – | |
| role | t | ✔ | `admin` \| `supervisor` |
| mobile, avatar_url | t | – | |
| is_active | b | – | default true |

### admin_users
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| profile_id | u | – | FK profiles.id CASCADE |
| employee_id | u | – | FK employees.id SET NULL |
| permissions | jsonb | – | default `{}` |
| is_active | b | – | default true |

### supervisors
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | **used as work_assignments.supervisor_id** |
| company_id | u | – | FK companies.id CASCADE |
| profile_id | u | – | FK profiles.id CASCADE (login identity) |
| supervisor_id | t | ✔ | human code, UNIQUE (e.g. `SUP001`) |
| full_name | t | ✔ | |
| email, mobile, designation, department, assigned_locations | t | – | |
| account_status | t | ✔ | `active` \| `inactive` \| `suspended` |

### employees
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| employee_id | t | ✔ | UNIQUE human code (e.g. `EMP503DE8B0`) |
| full_name | t | ✔ | |
| date_of_birth | d | – | |
| gender | t | – | |
| mobile_number, alternate_phone, email | t | – | |
| address, city, state, pin_code | t | – | |
| joining_date | d | – | |
| department, designation, employee_type | t | – | |
| assigned_supervisor | u | – | FK supervisors.id SET NULL |
| employment_status | t | ✔ | see §2 |
| emergency_contact, emergency_phone | t | – | |
| photo_path, remarks | t | – | |

### employee_documents
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| employee_id | u | ✔ | FK employees.id CASCADE |
| document_type | t | ✔ | |
| file_name, file_path | t | ✔ | file_path = storage path |
| file_size | bigint | – | |
| mime_type | t | – | |
| uploaded_by | u | – | FK profiles.id SET NULL |
| uploaded_at | ts | – | default now() |

### work_assignments
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| work_id | t | ✔ | UNIQUE human code (e.g. `WKA0UC3Q4G`) |
| work_name | t | ✔ | |
| work_category, description | t | – | |
| work_location, complete_address, map_link | t | – | |
| work_date | d | – | drives Today/Upcoming filtering (Asia/Kolkata) |
| start_date, end_date | d | – | |
| reporting_time, expected_completion_time | time | – | |
| priority | t | ✔ | see §2, default `medium` |
| instructions, remarks | t | – | |
| status | t | ✔ | see §2, default `draft` |
| supervisor_id | u | – | FK supervisors.id SET NULL |
| created_by | u | – | FK profiles.id SET NULL |

### work_assignment_employees
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| work_id | u | ✔ | FK work_assignments.id CASCADE |
| employee_id | u | ✔ | FK employees.id CASCADE |
| assigned_by | u | – | FK profiles.id SET NULL |
| assigned_at | ts | – | default now() |
| | | | UNIQUE(work_id, employee_id) |

### work_documents
Same shape as employee_documents but `work_id` FK → work_assignments.id CASCADE.

### attendance_sessions
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| employee_id | u | ✔ | FK employees.id CASCADE |
| work_id | u | – | FK work_assignments.id SET NULL |
| supervisor_id | u | – | FK supervisors.id SET NULL |
| department | t | – | |
| login_time, logout_time | ts | – | |
| duration_minutes | i | – | |
| attendance_status | t | ✔ | see §2, default `incomplete` |

### attendance_events
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| employee_id | u | ✔ | FK employees.id CASCADE |
| work_id | u | – | FK work_assignments.id SET NULL |
| supervisor_id | u | ✔ | FK supervisors.id SET NULL |
| attendance_type | t | ✔ | `login` \| `logout` |
| timestamp | ts | ✔ | default now() |
| photo_path | t | – | storage path |
| verification_status | t | – | see §2 |
| location | t | – | |
| device_metadata | jsonb | – | default `{}` |
| adjusted | b | – | default false |
| adjusted_by, adjusted_at | u/ts | – | |

### attendance_adjustments
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| attendance_event_id | u | ✔ | FK attendance_events.id CASCADE |
| adjusted_by | u | – | FK profiles.id SET NULL |
| adjustment_type | t | ✔ | |
| old_value, new_value | jsonb | – | |
| reason | t | ✔ | |

### biometric_verifications
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| employee_id | u | ✔ | FK employees.id CASCADE |
| attendance_event_id | u | ✔ | FK attendance_events.id CASCADE |
| method | t | – | e.g. `fingerprint`, `face` |
| confidence | n(5,2) | – | |
| verified | b | – | |
| metadata | jsonb | – | default `{}` |

### work_progress_updates
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| work_id | u | ✔ | FK work_assignments.id CASCADE |
| supervisor_id | u | – | FK supervisors.id SET NULL |
| update_text | t | – | |
| progress_percentage | i | – | CHECK 0–100 |
| created_at | ts | – | default now() |

### daily_work_conditions
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| work_id | u | – | FK work_assignments.id SET NULL |
| supervisor_id | u | – | FK supervisors.id SET NULL |
| report_date | d | ✔ | default current_date |
| location | t | – | |
| reporting_time | time | – | |
| work_condition, work_progress | t | – | |
| employees_present, employees_absent | i | – | default 0 |
| issues, materials_status, equipment_status, supervisor_remarks | t | – | |

### work_condition_photos
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| condition_id | u | ✔ | FK daily_work_conditions.id CASCADE |
| file_name, file_path | t | ✔ | |
| file_size | bigint | – | |
| mime_type, caption | t | – | |
| uploaded_at | ts | – | default now() |

### salary_rates
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| employee_id | u | ✔ | FK employees.id CASCADE |
| salary_type | t | ✔ | `hourly` \| `daily` \| `monthly` |
| hourly_rate, daily_rate, monthly_rate, overtime_rate | n(12,2) | – | default 0 |
| effective_from | d | – | |
| is_active | b | – | default true |

### salary_bills
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| bill_number | t | ✔ | UNIQUE |
| employee_id | u | ✔ | FK employees.id CASCADE |
| period_start, period_end | d | – | legacy period columns, kept for existing rows |
| salary_type | t | ✔ | `hourly` \| `daily` \| `monthly` |
| total_hours, total_days, overtime_hours | n(10,2) | – | default 0 |
| gross_amount, deductions, net_amount, paid_amount | n(12,2) | – | default 0 |
| start_date, end_date | d | – | period actually read/written by the app |
| hourly_rate, daily_rate | n(12,2) | – | set only for the matching `salary_type` |
| basic_amount, overtime, allowances, bonus | n(12,2) | ✔ | default 0 |
| advance_payment, previous_balance | n(12,2) | ✔ | default 0 |
| computed_amount, final_amount | n(12,2) | ✔ | default 0 |
| remarks | t | – | |
| status | t | ✔ | default `generated` |
| payment_status | t | ✔ | see §2, default `unpaid` |
| generated_by | u | – | FK profiles.id SET NULL |
| generated_at | ts | – | |
| pdf_path | t | – | |

### salary_bill_items
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| salary_bill_id | u | ✔ | FK salary_bills.id CASCADE |
| employee_id | u | ✔ | FK employees.id CASCADE |
| salary_type | t | – | |
| rate | n(12,2) | – | |
| hours, days | n(10,2) | – | |
| amount | n(12,2) | – | |

### salary_payments
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| salary_bill_id | u | ✔ | FK salary_bills.id CASCADE |
| amount | n(12,2) | ✔ | |
| payment_date | d | – | |
| method, reference | t | – | |
| recorded_by | u | – | FK profiles.id SET NULL |

### employee_reports
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| company_id | u | – | FK companies.id CASCADE |
| report_id | t | ✔ | UNIQUE human code |
| employee_id | u | ✔ | FK employees.id CASCADE |
| start_date, end_date | d | – | |
| report_type | t | – | |
| data_summary | jsonb | – | default `{}` |
| pdf_path | t | – | |
| generated_by | u | – | FK profiles.id SET NULL |
| generated_at | ts | – | |
| status | t | ✔ | default `generated` |

### notifications
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| user_id | u | ✔ | **recipient profiles.id** |
| user_type | t | – | `admin` \| `supervisor` |
| title | t | ✔ | |
| message | t | – | |
| type | t | – | e.g. `work_assignment` |
| entity_id | u | – | polymorphic target id |
| entity_type | t | – | e.g. `work_assignment` |
| is_read | b | – | default false |
| created_at | ts | – | default now() |

### audit_logs
| Column | Type | Req | Notes |
|---|---|---|---|
| id | u | PK | |
| user_id | u | – | profiles.id, NULL for system events |
| user_type | t | – | `admin` \| `supervisor` \| NULL |
| action | t | ✔ | e.g. `work_assignment_created` |
| entity_type, entity_id | t/u | – | |
| details | jsonb | – | default `{}` |
| created_at | ts | – | default now() |

---

## 4. Data Flow Rules

**Work assignment creation** must use the RPC `create_work_assignment(work_data jsonb, employee_ids uuid[], supervisor_id uuid)`:
- validates the admin identity and company,
- validates supervisor (active, same company) and employees (active, same company),
- inserts the assignment + all mappings + notification + audit row **atomically**,
- returns `work_assignments.id`.

**Supervisor app reads:**
- Active work lists: `status IN ('assigned','in_progress')`, `supervisor_id = <resolved supervisors.id>`.
- Today: `work_date = today(Asia/Kolkata)`; Upcoming: `work_date > today(Asia/Kolkata)`.
- Date-only columns are compared as **dates in Asia/Kolkata**, never as UTC timestamps.

**Realtime:** both apps subscribe to `work_assignments`, `work_assignment_employees`,
`employees`, `notifications`, `attendance_events`, `work_progress_updates`,
`daily_work_conditions` and always RE-FETCH authoritative rows after any event.
Realtime is a trigger to refetch — never the source of truth.

---

## 5. Storage Buckets (all private, signed URLs only)

`company-assets`, `employee-photos`, `employee-documents`, `work-documents`,
`attendance-photos`, `work-condition-photos`, `generated-reports`, `salary-bills`

- File bytes live in Storage; metadata rows live in the tables above (`file_path`).
- Supervisors may upload only to `attendance-photos` and `work-condition-photos`.
- Admins manage all buckets.
- The service-role key NEVER appears in Flutter code or browser JavaScript.

---

## 6. RLS Rules (enforced, never disabled)

| Role | Rights |
|---|---|
| Admin (`admin_users.is_active`) | Full CRUD on all company records |
| Supervisor | Read own profile; read works where `work_assignments.supervisor_id = current_supervisor_id()`; read assigned employees + their documents + work documents/mappings of own works; insert own attendance events/sessions, progress updates, daily conditions, condition photos; update own work's **status only**; read own notifications |
| Supervisor (denied) | Editing admin-owned assignment fields, other supervisors' records, salary data, audit logs |

Helper functions (SECURITY DEFINER, STABLE): `is_admin()`, `current_supervisor_id()`, `current_company_id()`, `current_profile_id()` — they prevent policy self-recursion.
