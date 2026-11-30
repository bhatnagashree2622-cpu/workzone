-- ============================================================================
-- Migration: Daily work report approval workflow
-- Target:    EXISTING WorkZone databases (idempotent, safe to re-run)
-- Date:      2026-11-15
--
-- Adds admin review columns to daily_work_conditions:
--   approval_status  pending | approved | rejected   (default pending)
--   admin_remarks    admin comment / rejection reason
--   approved_by      profiles.id of the reviewing admin
--   approved_at      review timestamp
--
-- Existing rows default to 'pending' so admins can review old reports too.
-- ============================================================================

alter table public.daily_work_conditions
    add column if not exists approval_status text default 'pending';
alter table public.daily_work_conditions
    add column if not exists admin_remarks text;
alter table public.daily_work_conditions
    add column if not exists approved_by uuid
        references public.profiles(id) on delete set null;
alter table public.daily_work_conditions
    add column if not exists approved_at timestamptz;

-- CHECK constraint (recreate idempotently under the standard name)
alter table public.daily_work_conditions
    drop constraint if exists daily_work_conditions_approval_status_check;
alter table public.daily_work_conditions
    add constraint daily_work_conditions_approval_status_check
    check (approval_status in ('pending','approved','rejected'));

create index if not exists idx_daily_conditions_approval
    on public.daily_work_conditions(approval_status);

-- Existing rows stay reviewable: anything without a review timestamp is pending
update public.daily_work_conditions
set approval_status = 'pending'
where approval_status is null;
