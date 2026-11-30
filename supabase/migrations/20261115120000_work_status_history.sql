-- ============================================================================
-- Migration: work status history + Accepted/Rejected statuses
-- Target:    EXISTING WorkZone databases (idempotent, safe to re-run)
-- Date:      2026-11-15
--
-- What this does:
--   1. Extends the work_assignments.status CHECK constraint with
--      'accepted' and 'rejected'.
--   2. Creates work_status_history (one row per status change).
--   3. Enables RLS + read policies (admin all / supervisor own work).
--   4. Adds trg_work_status_history so status changes made by authenticated
--      users (Supervisor App) are recorded automatically.
--   5. Backfills a 'system' starting row for existing work that has none.
--
-- The Flask backend records its own history rows (service role ->
-- auth.uid() is null -> trigger deliberately skips), so there is no
-- double-recording between the two paths.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1. Status CHECK constraint: drop whatever exists on the status column,
--    then re-create it with the extended value list.
-- ---------------------------------------------------------------------------
do $$
declare
    c record;
begin
    for c in
        select conname
        from pg_constraint
        where conrelid = 'public.work_assignments'::regclass
          and contype = 'c'
          and pg_get_constraintdef(oid) like '%status%'
    loop
        execute format('alter table public.work_assignments drop constraint %I', c.conname);
    end loop;
end $$;

alter table public.work_assignments
    add constraint work_assignments_status_check
    check (status in ('draft','assigned','accepted','in_progress','completed','pending','on_hold','cancelled','rejected'));

-- ---------------------------------------------------------------------------
-- 2. History table
-- ---------------------------------------------------------------------------
create table if not exists public.work_status_history (
    id uuid primary key default gen_random_uuid(),
    work_id uuid references public.work_assignments(id) on delete cascade,
    previous_status text,
    new_status text not null,
    updated_by uuid references public.profiles(id) on delete set null,
    updated_by_type text default 'admin'
        check (updated_by_type in ('admin','supervisor','system')),
    remarks text,
    created_at timestamptz default now()
);

create index if not exists idx_work_status_history_work
    on public.work_status_history(work_id, created_at);
create index if not exists idx_work_status_history_by
    on public.work_status_history(updated_by);

-- ---------------------------------------------------------------------------
-- 3. Row Level Security (read-only for clients)
-- ---------------------------------------------------------------------------
alter table public.work_status_history enable row level security;

drop policy if exists "Admins read status history" on public.work_status_history;
drop policy if exists "Supervisors read own work status history" on public.work_status_history;
create policy "Admins read status history" on public.work_status_history for select
    using (public.is_admin());
create policy "Supervisors read own work status history" on public.work_status_history for select
    using (work_id in (
        select id from public.work_assignments where supervisor_id = public.current_supervisor_id()
    ));

-- ---------------------------------------------------------------------------
-- 4. Trigger: record status changes made by authenticated users
--    (service-role changes are recorded explicitly by the Flask backend)
-- ---------------------------------------------------------------------------
create or replace function public.log_work_status_change()
returns trigger language plpgsql security definer as
$$
declare
    v_role text;
begin
    if old.status is distinct from new.status and auth.uid() is not null then
        select p.role into v_role from profiles p where p.id = auth.uid();
        insert into public.work_status_history
            (work_id, previous_status, new_status, updated_by, updated_by_type, created_at)
        values
            (new.id, old.status, new.status, auth.uid(), coalesce(v_role, 'admin'), now());
    end if;
    return new;
end $$;

drop trigger if exists trg_work_status_history on public.work_assignments;
create trigger trg_work_status_history
    after update of status on public.work_assignments
    for each row execute function public.log_work_status_change();

-- ---------------------------------------------------------------------------
-- 5. Backfill: give every existing work assignment a starting timeline row
--    (only where no history exists yet - re-running is safe)
-- ---------------------------------------------------------------------------
insert into public.work_status_history
    (work_id, previous_status, new_status, updated_by_type, created_at)
select w.id, null, w.status, 'system', coalesce(w.created_at, now())
from public.work_assignments w
where not exists (
    select 1 from public.work_status_history h where h.work_id = w.id
);
