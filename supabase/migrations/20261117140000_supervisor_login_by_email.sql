-- ============================================================================
-- Migration: resolve a supervisor from EITHER linked login
-- Target:    EXISTING WorkZone databases (idempotent, safe to re-run)
-- Date:      2026-11-17
--
-- Why this exists (live-data evidence):
--   "Add Supervisor" created an auth account + profiles row for the login
--   email (e.g. nagashreebhat242903@gmail.com), while the supervisors row
--   still carried the older seeded profile (super@123.com) in profile_id.
--
--   Both public.current_supervisor_id() (RLS) and the Supervisor App used
--   ONLY `supervisors.profile_id = auth.uid()`. So when the supervisor signed
--   in with the account the admin had just created for them:
--     - current_supervisor_id() returned NULL  -> every RLS predicate
--       `supervisor_id = current_supervisor_id()` filtered out their work,
--       and the app showed "No active supervisor profile linked to this
--       account." / an empty Today's Work list.
--
-- What this migration does (all idempotent):
--   1. current_supervisor_id() also matches the profile's EMAIL against
--      supervisors.email (only for profiles with role = 'supervisor').
--   2. The supervisors SELECT policy delegates to that same function, so the
--      app can read its own supervisors row through either login.
--   3. Links any supervisor-email profile that has no company to the
--      supervisor's company (keeps company-scoped features working).
--
-- It never deletes a profile, never rewrites supervisors.profile_id, and
-- never touches work_assignments or employee data.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1. current_supervisor_id(): profile_id OR matching login email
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
    where s.account_status = 'active'
      and (
            -- primary link: the supervisors row points at this profile
            s.profile_id = auth.uid()
            -- secondary link: this supervisor's contact/login email matches
            -- the signed-in supervisor profile's email
            or (
                s.email is not null
                and exists (
                    select 1 from profiles p
                    where p.id = auth.uid()
                      and p.role = 'supervisor'
                      and lower(p.email) = lower(s.email)
                )
            )
          )
    order by (s.profile_id = auth.uid()) desc, s.created_at
    limit 1;
    return v_id;
end $$;

grant execute on function public.current_supervisor_id() to authenticated;

-- ---------------------------------------------------------------------------
-- 2. Supervisors can read their own row through either login
-- ---------------------------------------------------------------------------
drop policy if exists "Supervisors read own record" on public.supervisors;
create policy "Supervisors read own record" on public.supervisors
    for select using (
        profile_id = auth.uid()
        or id = public.current_supervisor_id()
        or public.is_admin()
    );

-- ---------------------------------------------------------------------------
-- 3. Company-link any supervisor login profile that is missing one
-- ---------------------------------------------------------------------------
update public.profiles p
   set company_id = s.company_id
  from public.supervisors s
 where p.role = 'supervisor'
   and p.company_id is null
   and s.company_id is not null
   and lower(p.email) = lower(s.email);

-- ---------------------------------------------------------------------------
-- 4. Verification (read-only; safe to run on its own)
-- ---------------------------------------------------------------------------
select s.supervisor_id,
       s.full_name,
       s.profile_id          as linked_profile,
       p.email               as linked_email,
       s.company_id
  from public.supervisors s
  left join public.profiles p on p.id = s.profile_id
 order by s.created_at;

select id, email, role, company_id
  from public.profiles
 where role = 'supervisor'
 order by created_at;
