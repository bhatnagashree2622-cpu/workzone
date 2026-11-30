-- ============================================================================
-- Migration: link supervisors (and employees) that have no company
-- Target:    EXISTING WorkZone databases (idempotent, safe to re-run)
-- Date:      2026-11-17
--
-- Why:
--   create_work_assignment() and the work.add flow validate that the chosen
--   supervisor belongs to the admin's company:
--
--       "Selected supervisor is invalid, inactive, or belongs to another
--        company"
--
--   A supervisor row with company_id IS NULL fails that check, because
--   NULL <> admin_company_id. The default supervisor seeded by older setup
--   scripts (SUP001) was created without a company, which is what produced
--   that error for every assignment.
--
-- This script:
--   1. Makes sure the default company row exists (same values as the seed).
--   2. Links supervisors with company_id IS NULL to it - but ONLY when there
--      is exactly one company, so it can never guess wrong in a multi-company
--      deployment.
--   3. Does the same for employees with company_id IS NULL.
--   4. Never updates a row that already has a company, and never deletes
--      anything.
-- ============================================================================

-- 1. Default company (same ON CONFLICT DO NOTHING as the seed data)
insert into public.companies (id, name, tagline, address, city, state, pin_code, currency, timezone)
values ('11111111-1111-1111-1111-111111111111',
        'WORKZONE Solutions Pvt. Ltd.',
        'Smart Workforce. Better Management.',
        'Corporate Office, Workzone Campus', 'Hyderabad', 'Telangana', '500032',
        'INR', 'Asia/Kolkata')
on conflict (id) do nothing;

-- 2 + 3. Link unlinked rows, only when the company is unambiguous
do $$
declare
    v_company uuid;
    v_count   bigint;
    n         bigint;
begin
    select count(*) into v_count from public.companies;

    if v_count = 0 then
        raise notice 'No companies exist - nothing to link.';
        return;
    end if;

    if v_count > 1 then
        raise notice 'Multiple companies exist - automatic linking SKIPPED to avoid guessing. Link supervisors.company_id manually.';
        return;
    end if;

    select id into v_company from public.companies order by created_at, id limit 1;

    update public.supervisors
       set company_id = v_company, updated_at = now()
     where company_id is null;
    get diagnostics n = row_count;
    raise notice 'Linked % supervisor(s) to company %.', n, v_company;

    update public.employees
       set company_id = v_company, updated_at = now()
     where company_id is null;
    get diagnostics n = row_count;
    raise notice 'Linked % employee(s) to company %.', n, v_company;
end $$;

-- 4. Verification (read-only; safe to run on its own)
select id, supervisor_id, full_name, company_id, account_status
from public.supervisors
order by created_at;
