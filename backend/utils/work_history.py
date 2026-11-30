"""
WORKZONE - Work status history helpers

Shared by the work and assignments blueprints so every status-changing
endpoint records an audit trail in work_status_history.

Division of responsibility (no double-recording):
  - Flask backend (service role, auth.uid() is null)  -> record_status_change()
  - Supervisor App (authenticated JWT)                -> trg_work_status_history
    database trigger in supabase/workzone_complete_setup.sql
"""
from flask import session

# Keep in sync with the work_assignments.status CHECK constraint
# (supabase/workzone_complete_setup.sql and supabase/migrations/).
WORK_STATUSES = (
    "draft",
    "assigned",
    "accepted",
    "in_progress",
    "on_hold",
    "completed",
    "rejected",
    "cancelled",
    "pending",  # legacy value kept for old rows
)


def record_status_change(svc, work_id, previous_status, new_status, remarks=None,
                         updated_by=None, updated_by_type=None):
    """
    Insert a work_status_history row.

    Returns True when a row was written, False otherwise.
    NEVER raises: history must not block the status update itself.
    """
    if svc is None or not work_id or previous_status == new_status:
        return False
    if updated_by is None:
        updated_by = (session.get("user") or {}).get("id")
    if updated_by_type is None:
        updated_by_type = session.get("user_role") or "admin"
    # The column has CHECK (updated_by_type in ('admin','supervisor','system'));
    # normalise anything else so a stray role value cannot fail the insert.
    if updated_by_type not in ("admin", "supervisor", "system"):
        updated_by_type = "admin"
    try:
        svc.table("work_status_history").insert({
            "work_id": work_id,
            "previous_status": previous_status,
            "new_status": new_status,
            "updated_by": updated_by,
            "updated_by_type": updated_by_type,
            "remarks": (remarks or None) and str(remarks)[:1000],
        }).execute()
        return True
    except Exception as exc:
        # Never block the status update itself, but do NOT hide the failure:
        # an invisible history gap is what made the History page look empty.
        from flask import current_app
        current_app.logger.warning(
            "work_status_history insert failed for work=%s (%s -> %s): %s",
            work_id, previous_status, new_status, exc)
        return False
