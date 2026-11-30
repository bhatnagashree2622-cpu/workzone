-- =============================================================================
-- WORKZONE migration: give salary_bills the columns the application writes
--
-- PROBLEM
--   backend/routes/salary.py inserts 14 columns that do not exist on
--   salary_bills, so every "Generate Salary Bill" fails with:
--
--     PGRST204: Could not find the 'advance_payment' column of
--               'salary_bills' in the schema cache
--
--   The table was created by supabase/workzone_complete_setup.sql with a
--   different shape (period_start/period_end, gross_amount, net_amount,
--   overtime_hours) than the application reads and writes
--   (start_date/end_date, computed_amount, final_amount, overtime, ...).
--
--   Confirmed at the time of writing: salary_bills contains 0 rows, so the
--   insert has never succeeded and no data is at risk.
--
-- SAFETY / IDEMPOTENCY
--   * Every statement is safe to run more than once (IF NOT EXISTS / guarded
--     UPDATEs), so re-running never damages data.
--   * Existing rows are preserved. New columns default to 0 / NULL.
--   * A conditional backfill copies the legacy period_*/gross_*/net_* values
--     into the new columns so any row that already exists still renders.
--   * Ends with NOTIFY pgrst so PostgREST reloads its schema cache and the
--     columns are usable immediately (otherwise the PGRST204 persists until
--     the next schema change).
--
-- NOTE: payment_status is intentionally NOT changed. Its CHECK constraint
--   (unpaid|partially_paid|paid|cancelled) is the documented contract in
--   docs/WORKZONE_DATABASE_CONTRACT.md; the application code was aligned to
--   that vocabulary in the same change as this migration.
-- =============================================================================

begin;

alter table salary_bills
    add column if not exists start_date       date,
    add column if not exists end_date         date,
    add column if not exists hourly_rate      numeric(12,2),
    add column if not exists daily_rate       numeric(12,2),
    add column if not exists basic_amount     numeric(12,2) not null default 0,
    add column if not exists overtime         numeric(12,2) not null default 0,
    add column if not exists allowances       numeric(12,2) not null default 0,
    add column if not exists bonus            numeric(12,2) not null default 0,
    add column if not exists advance_payment  numeric(12,2) not null default 0,
    add column if not exists previous_balance numeric(12,2) not null default 0,
    add column if not exists computed_amount  numeric(12,2) not null default 0,
    add column if not exists final_amount     numeric(12,2) not null default 0,
    add column if not exists remarks          text,
    add column if not exists status           text not null default 'generated';

-- ---------------------------------------------------------------------------
-- Backfill: carry legacy values forward so pre-existing rows (if any) still
-- show a period and a payable amount. Guarded, so a re-run changes nothing.
-- ---------------------------------------------------------------------------
update salary_bills
   set start_date = period_start
 where start_date is null and period_start is not null;

update salary_bills
   set end_date = period_end
 where end_date is null and period_end is not null;

update salary_bills
   set computed_amount = gross_amount
 where computed_amount = 0
   and gross_amount is not null and gross_amount <> 0;

update salary_bills
   set final_amount = net_amount
 where final_amount = 0
   and net_amount is not null and net_amount <> 0;

commit;

-- Make PostgREST re-read the schema so the new columns resolve right away.
notify pgrst, 'reload schema';
