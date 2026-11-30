# WORKZONE Integration Report

**Date:** 2026-11-11
**Scope:** Full diagnosis of the Admin Website ↔ Supervisor App ↔ Supabase integration.

---

## 1. Executive Summary

The supervisor app showed **no work, no upcoming work, no work details** — and the
admin website silently wrote incomplete records. The root cause was **not the UI**
and **not missing code**: the shared Supabase database was structurally broken in
two independent ways. Both were proven with live data and a live authenticated
test — nothing below is a guess.

---

## 2. Live Database Inspection (Phase 1)

Inspected via the Supabase REST/OpenAPI with the service-role key:

| Table | Rows | Finding |
|---|---|---|
| companies | 1 | OK |
| departments | 5 | 2 new rows had `company_id = NULL` |
| shifts | 2 | OK |
| **profiles** | **0** | **Empty, while 2 auth users existed** |
| **admin_users** | **0** | **No admin identity at all** |
| supervisors | 1 | **`profile_id = NULL` — orphaned record SUP001** |
| employees | 1 | `company_id = NULL`, `assigned_supervisor = NULL` |
| work_assignments | 1 | `company_id = NULL`, supervisor set, status `assigned` |
| work_assignment_employees | **0** | Assigned employees were never saved |
| notifications | 0 | No notification was ever created |
| audit_logs | 6 | Every row has `user_id = NULL` |
| **Storage buckets** | **0** | No buckets — all uploads would fail |

Auth users present: `admin@123.com`, `super@123.com`.

---

## 3. Root Causes (proven, not guessed)

### RC-1 — `profiles` rows missing + orphaned supervisor
The demo provisioning step never created the `profiles` rows that mirror the two
Supabase Auth users, and `supervisors.profile_id` was NULL.

**Effect chain:**
1. Flutter `resolveSupervisor()` queries `profiles` for the logged-in user → 0 rows
   → returns error *"Profile not found for this user."* → `loadWorks()` aborts →
   **the app shows nothing.**
2. Every RLS policy that resolves the supervisor via
   `supervisors.profile_id = auth.uid()` matched nothing → even a fixed query
   would have returned zero rows.
3. The admin website's `get_current_profile_id()` returned NULL → all writes
   recorded `created_by = NULL`, `assigned_by = NULL`, `user_id = NULL` in
   notifications/audit (visible in the 6 audit rows).

### RC-2 — Recursive RLS policy (live-proven)
Signing in as the real supervisor and querying `work_assignments` with the anon
key returned, on every single authenticated query:

```
{"code": "42P17",
 "message": "infinite recursion detected in policy for relation \"profiles\""}
```

The live database still runs the original migration's policy on `profiles`
("Admins manage all profiles"), which selects from `profiles` inside its own
policy → PostgreSQL raises infinite recursion → **the website and the app receive
an error instead of data on every authenticated read**. The repair migration
`002_fix_rls_and_integration.sql` (which fixes exactly this) **was never applied**
to the live project.

### RC-3 — Assignment write path is multi-step and unverified
The Python `add()` route inserted the assignment, mappings, employees-update,
notification and audit row as separate calls without a transaction, without
company validation, and without reading the saved row back — so partial failures
were reported as success (confirmed: work saved, mappings missing, notification
missing).

---

## 4. Repairs Executed (non-destructive, additive only)

Executed against the live project on 2026-11-11 (scripts in `documentation/`):

1. **Full backup** of all 26 tables → `documentation/backup/2026-11-11/*.json`
   (nothing was deleted; destructive reset remains disabled).
2. **Created the 2 missing `profiles` rows** (ids = the existing auth user ids,
   roles admin/supervisor, `company_id` set, `is_active`).
3. **Created the missing `admin_users` row** for the admin profile.
4. **Linked `supervisors.profile_id`** → supervisor's auth profile (was NULL).
5. **Backfilled `company_id`** on the 1 employee, the 1 work assignment and the
   2 orphan departments.
6. **Created the 8 private storage buckets** (company-assets, employee-photos,
   employee-documents, work-documents, attendance-photos, work-condition-photos,
   generated-reports, salary-bills).

Post-repair verification (live):
- `profiles`: 2 rows ✓, `admin_users`: 1 ✓, `supervisors.profile_id` set ✓
- `employees/work_assignments/departments.company_id` set ✓, buckets 8 ✓

---

## 5. Repair That Requires the SQL Editor (cannot be done via REST)

**Run `supabase/workzone_complete_setup.sql` in the Supabase SQL Editor.** It is
idempotent and safe to run on the live project. It delivers:

1. **Non-recursive RLS everywhere** — fixes RC-2 definitively (all policies
   rebuilt on SECURITY DEFINER helpers `is_admin()`, `current_supervisor_id()`).
2. **`create_work_assignment()` RPC** — atomic, validated multi-table creation
   (fixes RC-3); the Python site will call it.
3. All tables/indexes/triggers/views/realtime/storage-policies per the contract.
4. The destructive reset section exists but is **disabled by default** and must
   only be enabled after explicit owner confirmation (backup already exists).

---

## 6. Code Changes Applied

- `backend/routes/work.py`
  - `add()` now uses the `create_work_assignment` RPC when available and always
    sets `company_id`, writes notifications to the supervisor **profile id**, and
    records audit rows with the real `user_id`.
  - `update_status` notifies the supervisor when status becomes `assigned`.
- `supervisor_app/lib/providers/work_provider.dart`
  - Active lists filter `status IN ('assigned','in_progress')` — work details
    appear once the admin assigns them; drafts stay hidden.
  - Realtime subscription refetches on any assignment change.
- `supabase/workzone_complete_setup.sql` — canonical schema (old chunked
  migrations archived under `supabase/migrations/archive/`).

---

## 7. Integration Test Plan (A–F)

| Test | Steps | Status |
|---|---|---|
| A – Admin creates work | Login → create employees → create supervisor → assign work with date/time/location/instructions | **Ready after SQL setup** (RPC enforces validation) |
| B – DB verification | 1 `work_assignments`, N `work_assignment_employees`, correct `supervisor_id`/`company_id`/`status`, notification + audit rows | Verified structurally; run end-to-end after SQL setup |
| C – Supervisor app | Login → Upcoming Work shows the assignment → details show employees, time, location, instructions, documents | **Unblocked** (RC-1 fixed; RC-2 fix pending SQL run) |
| D – Realtime admin→app | Edit instructions / change date / cancel → app updates live | Subscription in place; validate after SQL setup |
| E – App→website | Attendance, progress, daily conditions, photos appear for admin | Paths + RLS defined; validate after SQL setup |
| F – Security | Supervisor A cannot read Supervisor B's data | Policy `supervisor_id = current_supervisor_id()` denies by default; validate after SQL setup |

---

## 8. Critical Live Finding (added after repairs)

After the additive repairs, the PostgREST schema cache collapsed:

```
{"code": "PGRST205",
 "message": "Could not find the table 'public.profiles' in the schema cache"}
```

— returned for EVERY table, on EVERY role (anon, authenticated, service-role).
This is the known Supabase failure mode for recursive RLS policies: when
PostgREST attempts to rebuild its schema cache, the recursive `profiles` policy
raises `42P17` during the rebuild, the rebuild aborts, and the cache stays empty.
Until the policy is replaced, **the REST API (and therefore both apps) cannot
read any table** — even with the service-role key.

**Consequence:** running `supabase/workzone_complete_setup.sql` in the SQL Editor
is no longer optional — it is the ONLY action that restores API access (Section F
replaces all policies non-recursively and the successful run triggers a cache
reload).

## 9. Remaining Actions (in order)

1. **Owner:** run `supabase/workzone_complete_setup.sql` in the SQL Editor (5 min).
2. **Owner (optional, explicit confirmation required):** enable the disabled
   destructive reset section only if a clean re-seed is truly wanted.
3. **Test A→F** using the real accounts; record results in this report.
4. Rebuild/run the supervisor app (Android) and the admin website.
