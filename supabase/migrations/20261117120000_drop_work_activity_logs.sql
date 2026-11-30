-- ============================================================================
-- Migration: remove duplicate work activity history objects
-- Target:    EXISTING WorkZone databases (idempotent, safe to re-run)
-- Date:      2026-11-17
--
-- Why:
--   An earlier revision added a second history table (work_activity_logs)
--   alongside the existing public.work_status_history. That is a duplicate of
--   an equivalent table, and its trigger had two defects that would break
--   status updates outright:
--
--     1. actor_id is NOT NULL but the trigger inserted auth.uid(), which is
--        NULL when the Flask backend writes through the service role -> the
--        UPDATE itself aborted with a NOT NULL violation.
--     2. the action CHECK only allowed assign|accept|start|complete|reject|
--        reassign while the function emitted 'update' for draft/cancelled/
--        on_hold/pending -> CHECK violation.
--
--   History is already fully provided by public.work_status_history:
--     - authenticated users (Supervisor App): trg_work_status_history
--     - Flask backend (service role):
--       backend/utils/work_history.py::record_status_change()
--
-- This script only drops the redundant objects. It never touches
-- work_status_history, work_assignments, or any data.
-- ============================================================================

drop trigger if exists trg_record_work_activity on public.work_assignments;

drop function if exists public.record_work_activity();

drop table if exists public.work_activity_logs;
