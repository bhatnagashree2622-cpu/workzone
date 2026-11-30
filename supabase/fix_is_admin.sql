-- ============================================================================
-- WORKZONE - DATABASE FIX (non-destructive, idempotent)
-- ============================================================================
-- Run in: Supabase Dashboard -> SQL Editor -> New query -> paste -> Run
--
-- This script ONLY replaces function definitions.
-- It does NOT drop, truncate, delete or reset any table or data.
-- ============================================================================
--
-- DEFECT 1 - public.is_admin() always fails
--   ERROR: SET is not allowed in a non-volatile function  (SQLSTATE 0A000)
--
--   The function was created STABLE with a `set search_path = public;`
--   statement INSIDE its body. PostgreSQL forbids running a SET command in a
--   non-VOLATILE (STABLE/IMMUTABLE) function, so every call raises.
--
--   Consequences:
--     * every RLS policy that calls is_admin() fails when a table has rows
--     * create_work_assignment() (used by the Admin Website) aborts
--     * the Admin Website cannot assign work to a supervisor
--
--   FIX: move `set search_path` into the function SET clause. This is the
--   PostgreSQL-recommended form and is also more secure, because the search
--   path is pinned at creation time and cannot be hijacked.
--
-- DEFECT 2 - public.set_work_status() does not exist
--   The Supervisor app calls this RPC (WorkProvider.updateStatus) to accept,
--   reject, start and complete assigned work. Without it every status change
--   fails with PGRST202 "Could not find the function".
--
--   FIX: create it. The existing trg_work_status_history trigger already
--   records the transition, so this function only annotates that history row
--   with the optional remark (it never double-records).
-- ============================================================================


-- ---------------------------------------------------------------------------
-- 1. The broken function
-- ---------------------------------------------------------------------------
create or replace function public.is_admin()
returns boolean language plpgsql stable security definer
set search_path = public
as
$$
begin
    return exists (
        select 1 from admin_users au
        where au.profile_id = auth.uid() and au.is_active = true
    );
end $$;


-- ---------------------------------------------------------------------------
-- 2. Pin the search path on the other SECURITY DEFINER helpers
--    (they work today, but an unpinned search_path in a SECURITY DEFINER
--     function is vulnerable to search_path hijacking)
-- ---------------------------------------------------------------------------
create or replace function public.current_supervisor_id()
returns uuid language plpgsql stable security definer
set search_path = public
as
$$
declare
    v_id uuid;
begin
    select s.id into v_id
    from supervisors s
    where s.profile_id = auth.uid() and s.account_status = 'active'
    limit 1;
    return v_id;
end $$;

create or replace function public.current_company_id()
returns uuid language plpgsql stable security definer
set search_path = public
as
$$
declare
    v_id uuid;
begin
    select company_id into v_id from profiles where id = auth.uid();
    return v_id;
end $$;

create or replace function public.current_profile_id()
returns uuid language plpgsql stable security definer
set search_path = public
as
$$
declare
    v_id uuid;
begin
    select id into v_id from profiles where id = auth.uid();
    return v_id;
end $$;


-- ---------------------------------------------------------------------------
-- 3. The missing status-update RPC used by the Supervisor app
--    Parameters match lib/providers/work_provider.dart:
--      supabase.rpc('set_work_status', params: {
--        'p_work_id': ..., 'p_status': ..., 'p_remarks': ...
--      })
-- ---------------------------------------------------------------------------
create or replace function public.set_work_status(
    p_work_id   uuid,
    p_status    text,
    p_remarks   text default null
)
returns jsonb language plpgsql security definer
set search_path = public
as
$$
declare
    v_sup uuid;
    v_old text;
    v_company uuid;
begin
    -- lock the row and read the current owner/status
    select supervisor_id, status, company_id
      into v_sup, v_old, v_company
      from work_assignments
     where id = p_work_id
     for update;

    if not found then
        raise exception 'WORKZONE: work assignment not found';
    end if;

    -- only the assigned supervisor may change the status
    if v_sup is null or v_sup <> public.current_supervisor_id() then
        raise exception 'WORKZONE: you are not the supervisor of this work';
    end if;

    if p_status not in
       ('accepted','in_progress','completed','pending','on_hold','cancelled','rejected') then
        raise exception 'WORKZONE: invalid status %', p_status;
    end if;

    update work_assignments
       set status = p_status, updated_at = now()
     where id = p_work_id;

    -- trg_work_status_history already recorded the transition for this
    -- authenticated user; attach the optional remark to that row instead of
    -- inserting a second history row.
    if p_remarks is not null and p_remarks <> '' then
        update work_status_history
           set remarks = p_remarks
         where id = (
             select h.id
               from work_status_history h
              where h.work_id = p_work_id
              order by h.created_at desc, h.id desc
              limit 1
         );
    end if;

    -- notify the admin account(s) so the Admin Website shows the update
    insert into notifications
        (user_id, user_type, title, message, type, entity_id, entity_type, company_id, created_at)
    select p.id, 'admin', 'Work status updated',
           format('Work %s is now %s.', w.work_id, p_status),
           'work_status', p_work_id, 'work_assignment', v_company, now()
      from profiles p
      join admin_users au on au.profile_id = p.id and au.is_active = true
      cross join work_assignments w
     where w.id = p_work_id
     limit 1;

    return jsonb_build_object(
        'id', p_work_id,
        'status', p_status,
        'previous_status', v_old
    );
end $$;

grant execute on function public.set_work_status(uuid, text, text) to authenticated;
grant execute on function public.set_work_status(uuid, text, text) to service_role;


-- ============================================================================
-- VERIFY - run this after applying. Every row must come back without error.
-- ============================================================================
-- select public.is_admin();                -- false for a supervisor, true for an admin
-- select public.current_supervisor_id();   -- the supervisor's supervisors.id
-- select public.current_company_id();
-- select public.current_profile_id();
-- select public.set_work_status('<work-uuid>', 'in_progress', 'test');
--
-- The Supervisor app then works end to end:
--   accept / reject / start / complete  -> set_work_status
--   admin sees the change               -> work_assignments + notifications
--   admin sees the timeline             -> work_status_history
-- ============================================================================
