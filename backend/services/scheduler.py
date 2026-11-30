"""
WORKZONE - Background Scheduler
Periodic jobs that keep supervisors and admins on top of deadlines:

  - scan_deadlines()        (every 30 min)  work due today / tomorrow / overdue
                                              -> notification to the supervisor
  - scan_missing_reports()  (hourly)        active work with no daily report
                                              for today -> reminder notification

Both jobs are idempotent: a notification is only created when none of the
same (user, type, entity) exists for the current day, so re-running the
job (or restarting the server) never spams the supervisor.

Guard rails:
  - Disabled while TESTING (pytest) or when WORKZONE_DISABLE_SCHEDULER=1.
  - Disabled when Supabase is not configured (nothing to scan).
  - APScheduler is optional: if it is not installed the app still runs.
"""
import logging
import os
from datetime import datetime, date, timedelta, timezone

logger = logging.getLogger(__name__)

# Work statuses that still need attention (keep in sync with WORK_STATUSES).
ACTIVE_STATUSES = ("assigned", "accepted", "in_progress", "pending")

# The single scheduler shared by the process (create_app may be called twice).
_scheduler = None


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def scheduler_disabled(app=None):
    """True when background jobs must not run."""
    if os.environ.get("WORKZONE_DISABLE_SCHEDULER") == "1":
        return True
    if app is not None and app.config.get("TESTING"):
        return True
    return False


def _utc_today():
    return datetime.now(timezone.utc).date()


def _parse_date(value):
    """Accept 'YYYY-MM-DD' or an ISO timestamp; return a date or None."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def _due_date(row):
    """The real deadline: end_date for ranges, otherwise work_date/start_date."""
    return _parse_date(row.get("end_date")) or _parse_date(row.get("work_date")) \
        or _parse_date(row.get("start_date"))


def _has_started(row, today):
    """True when the work should already be underway today."""
    start = _parse_date(row.get("start_date")) or _parse_date(row.get("work_date"))
    if start is None:
        return True  # no schedule info -> treat as ongoing
    return start <= today


def _already_notified(svc, user_id, ntype, entity_id, since_iso):
    """Dedupe: has this (user, type, entity) already been notified today?

    Fails closed: if the check itself errors we assume it was already sent,
    so a flaky network never turns into a notification flood.
    """
    try:
        res = (
            svc.table("notifications")
            .select("id")
            .eq("user_id", user_id)
            .eq("type", ntype)
            .eq("entity_id", entity_id)
            .gte("created_at", since_iso)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        return True


def _supervisor_profile_id(svc, supervisor_id):
    if not supervisor_id:
        return None
    try:
        res = (
            svc.table("supervisors")
            .select("profile_id")
            .eq("id", supervisor_id)
            .single()
            .execute()
        )
        row = res.data or {}
        return row.get("profile_id")
    except Exception:
        return None


def _notify(svc, profile_id, title, message, ntype, entity_id,
            entity_type="work_assignment"):
    """Insert one notification. Returns True when a row was written."""
    try:
        svc.table("notifications").insert({
            "user_id": profile_id,
            "user_type": "supervisor",
            "title": title,
            "message": message,
            "type": ntype,
            "entity_id": entity_id,
            "entity_type": entity_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
        return True
    except Exception:
        return False


def _fetch_active_work(svc):
    """All attention-worthy work assignments with a supervisor attached.

    Rows without a supervisor are filtered here (not via PostgREST) so the
    query stays compatible across supabase-py versions.
    """
    try:
        res = (
            svc.table("work_assignments")
            .select("id, work_id, work_name, supervisor_id, status, "
                    "work_date, start_date, end_date")
            .in_("status", list(ACTIVE_STATUSES))
            .execute()
        )
        return [r for r in (res.data or []) if r.get("supervisor_id")]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def scan_deadlines(app):
    """Notify supervisors about work that is overdue / due today / due tomorrow.

    Returns the number of notifications created (0 when unavailable).
    """
    svc = getattr(app, "supabase_service", None)
    if svc is None:
        return 0

    today = _utc_today()
    since_iso = datetime(today.year, today.month, today.day,
                         tzinfo=timezone.utc).isoformat()
    created = 0

    for row in _fetch_active_work(svc):
        due = _due_date(row)
        if due is None:
            continue

        if due < today:
            ntype = "deadline_overdue"
            title = "Work Overdue"
            message = (f"'{row.get('work_name')}' ({row.get('work_id')}) was due "
                       f"{(today - due).days} day(s) ago and is still "
                       f"{row.get('status')}.")
        elif due == today:
            ntype = "deadline_due_today"
            title = "Work Due Today"
            message = (f"'{row.get('work_name')}' ({row.get('work_id')}) "
                       f"is due today.")
        elif due == today + timedelta(days=1):
            ntype = "deadline_due_tomorrow"
            title = "Work Due Tomorrow"
            message = (f"'{row.get('work_name')}' ({row.get('work_id')}) "
                       f"is due tomorrow.")
        else:
            continue

        profile_id = _supervisor_profile_id(svc, row.get("supervisor_id"))
        if not profile_id:
            continue
        if _already_notified(svc, profile_id, ntype, row["id"], since_iso):
            continue
        if _notify(svc, profile_id, title, message, ntype, row["id"]):
            created += 1

    return created


def scan_missing_reports(app):
    """Remind supervisors of started, still-active work with no report today.

    Returns the number of notifications created (0 when unavailable).
    """
    svc = getattr(app, "supabase_service", None)
    if svc is None:
        return 0

    today = _utc_today()
    today_iso = today.isoformat()
    since_iso = datetime(today.year, today.month, today.day,
                         tzinfo=timezone.utc).isoformat()
    created = 0

    # work_ids that already have a report for today
    reported = set()
    try:
        res = (
            svc.table("daily_work_conditions")
            .select("work_id")
            .eq("report_date", today_iso)
            .execute()
        )
        reported = {r.get("work_id") for r in (res.data or []) if r.get("work_id")}
    except Exception:
        return 0  # cannot tell -> do not nag blindly

    for row in _fetch_active_work(svc):
        if not _has_started(row, today):
            continue
        if row.get("id") in reported:
            continue

        profile_id = _supervisor_profile_id(svc, row.get("supervisor_id"))
        if not profile_id:
            continue
        if _already_notified(svc, profile_id, "daily_report_reminder",
                             row["id"], since_iso):
            continue
        message = (f"No daily report has been submitted today for "
                   f"'{row.get('work_name')}' ({row.get('work_id')}).")
        if _notify(svc, profile_id, "Daily Report Missing", message,
                   "daily_report_reminder", row["id"]):
            created += 1

    return created


def _run(app, fn, label):
    """Job wrapper: one job failing must never kill the scheduler."""
    try:
        with app.app_context():
            count = fn(app)
        if count:
            logger.info("WORKZONE scheduler: %s created %d notification(s)",
                        label, count)
    except Exception:
        logger.exception("WORKZONE scheduler: %s failed", label)


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

def start_scheduler(app):
    """Start the background scheduler (idempotent).

    Returns the scheduler, or None when disabled/unavailable.
    """
    global _scheduler

    if scheduler_disabled(app):
        return None
    if not app.config.get("SUPABASE_CONFIGURED") or not getattr(app, "supabase_service", None):
        return None
    if _scheduler is not None:
        return _scheduler

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        logger.warning(
            "WORKZONE scheduler disabled: APScheduler is not installed "
            "(pip install apscheduler)."
        )
        return None

    sched = BackgroundScheduler(daemon=True)
    sched.add_job(_run, "interval", minutes=30, args=[app, scan_deadlines, "scan_deadlines"],
                  id="workzone_deadline_scan", replace_existing=True)
    sched.add_job(_run, "interval", hours=1, args=[app, scan_missing_reports, "scan_missing_reports"],
                  id="workzone_missing_report_scan", replace_existing=True)
    try:
        sched.start()
    except Exception:
        logger.exception("WORKZONE scheduler failed to start")
        return None

    _scheduler = sched
    app.extensions["workzone_scheduler"] = sched
    logger.info("WORKZONE scheduler started (deadlines every 30 min, "
                "missing-report check hourly).")
    return sched


def stop_scheduler():
    """Stop the shared scheduler (used by tests / graceful shutdown)."""
    global _scheduler
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass
        _scheduler = None
