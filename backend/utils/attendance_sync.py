"""
WORKZONE - Derive attendance_sessions from attendance_events.

Why this exists
---------------
`attendance_events` holds the raw login/logout scans written by the Supervisor
app. `attendance_sessions` holds the PAIRED login -> logout sessions that the
Working Hours pages, the Dashboard "Today's Working Hours" KPI and the
employee Reports all read.

Nothing in the codebase ever inserted a row into `attendance_sessions`, so
those pages always rendered empty ("No sessions found") even though raw
attendance events existed. This module pairs the raw events and upserts the
resulting sessions.

The sync is idempotent - re-running it neither duplicates nor loses rows - and
a session created by a login event is refreshed in place when its logout event
arrives later. It never raises: callers get a {"ok": ...} dict so a transient
Supabase failure degrades to "show nothing new" instead of a 500.
"""
from datetime import datetime


def _parse(ts):
    """Parse an ISO-8601 timestamp (or None) into a datetime, else None."""
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _build_session(login_ev, logout_ev, dept_by_id):
    """Turn a login event (+ optional logout event) into an attendance_sessions row."""
    login_time = login_ev.get("timestamp")
    logout_time = logout_ev.get("timestamp") if logout_ev else None

    duration_minutes = None
    if logout_time:
        t1, t2 = _parse(login_time), _parse(logout_time)
        if t1 and t2:
            duration_minutes = int(round((t2 - t1).total_seconds() / 60.0))

    return {
        "employee_id": login_ev.get("employee_id"),
        "work_id": login_ev.get("work_id"),
        "supervisor_id": login_ev.get("supervisor_id"),
        "department": dept_by_id.get(login_ev.get("employee_id")),
        "login_time": login_time,
        "logout_time": logout_time,
        "duration_minutes": duration_minutes,
        "attendance_status": "present" if logout_time else "incomplete",
    }


def _pair_sessions(events, dept_by_id):
    """Pair raw events into sessions, walking each employee's timeline in order.

    - a login closes any still-open login (that session stays 'incomplete')
    - a logout closes the open login -> 'present'
    - a logout with no open login is an orphan and is ignored
    - a login left open at the end becomes an 'incomplete' session
    """
    by_employee = {}
    for ev in events:
        by_employee.setdefault(ev.get("employee_id"), []).append(ev)

    sessions = []
    for emp_id in by_employee:
        open_login = None
        for ev in by_employee[emp_id]:
            etype = ev.get("attendance_type")
            if etype == "login":
                if open_login is not None:
                    sessions.append(_build_session(open_login, None, dept_by_id))
                open_login = ev
            elif etype == "logout":
                if open_login is None:
                    continue  # orphan logout - nothing to close
                sessions.append(_build_session(open_login, ev, dept_by_id))
                open_login = None
        if open_login is not None:
            sessions.append(_build_session(open_login, None, dept_by_id))
    return sessions


def sync_sessions(svc):
    """Reconcile `attendance_sessions` with `attendance_events`.

    Returns {"ok": bool, "inserted": int, "updated": int, "sessions": int}
    (plus "error" when ok is False). Never raises.
    """
    if svc is None:
        return {"ok": False, "error": "no service client"}

    try:
        events = (
            svc.table("attendance_events")
            .select("id, employee_id, work_id, supervisor_id, attendance_type, timestamp")
            .order("timestamp")
            .execute()
            .data
            or []
        )
    except Exception as exc:
        return {"ok": False, "error": f"attendance_events: {exc}"}

    if not events:
        return {"ok": True, "inserted": 0, "updated": 0, "sessions": 0}

    try:
        existing_rows = (
            svc.table("attendance_sessions")
            .select("id, employee_id, login_time, logout_time, "
                    "duration_minutes, attendance_status")
            .execute()
            .data
            or []
        )
    except Exception as exc:
        return {"ok": False, "error": f"attendance_sessions: {exc}"}

    try:
        employees = svc.table("employees").select("id, department").execute().data or []
        dept_by_id = {e.get("id"): e.get("department") for e in employees}
    except Exception:
        dept_by_id = {}

    # Index existing rows by (employee, parsed login time) so a re-run matches
    # regardless of how PostgREST formats the timestamp it returns.
    existing = {
        (row.get("employee_id"), _parse(row.get("login_time"))): row
        for row in existing_rows
    }

    derived = _pair_sessions(events, dept_by_id)

    inserted = 0
    updated = 0
    deleted = 0
    for sess in derived:
        key = (sess.get("employee_id"), _parse(sess.get("login_time")))
        row = existing.get(key)

        if row is None:
            try:
                svc.table("attendance_sessions").insert(sess).execute()
                inserted += 1
            except Exception:
                continue
            continue

        # The logout event may have arrived after this session was first
        # written as 'incomplete' - refresh it in place.
        changes = {}
        if _parse(row.get("logout_time")) != _parse(sess.get("logout_time")):
            changes["logout_time"] = sess.get("logout_time")
            changes["duration_minutes"] = sess.get("duration_minutes")
        if row.get("attendance_status") != sess.get("attendance_status"):
            changes["attendance_status"] = sess.get("attendance_status")

        if changes:
            try:
                svc.table("attendance_sessions").update(changes).eq("id", row["id"]).execute()
                updated += 1
            except Exception:
                continue

    # Drop sessions whose source events no longer exist (an admin deleted the
    # login event). Keeps the derived table an exact mirror of the events.
    expected = {(s.get("employee_id"), _parse(s.get("login_time"))) for s in derived}
    for row in existing_rows:
        key = (row.get("employee_id"), _parse(row.get("login_time")))
        if key in expected:
            continue
        try:
            svc.table("attendance_sessions").delete().eq("id", row["id"]).execute()
            deleted += 1
        except Exception:
            continue

    return {
        "ok": True,
        "inserted": inserted,
        "updated": updated,
        "deleted": deleted,
        "sessions": len(derived),
    }
