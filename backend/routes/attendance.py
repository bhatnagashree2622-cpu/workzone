"""
WORKZONE - Attendance Management Routes
Admin attendance monitoring, adjustments, and exception handling.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, session
from datetime import datetime, timedelta
import uuid
from collections import defaultdict
from backend.utils.auth_helpers import get_current_profile_id
from backend.utils.attendance_sync import sync_sessions

attendance_bp = Blueprint("attendance", __name__, url_prefix="/attendance")


def _service():
    return current_app.supabase_service


def _get_employees_map(svc):
    """Fetch all employees and return dict keyed by id."""
    try:
        emps = svc.table("employees").select("id, employee_id, full_name").execute().data or []
        return {e["id"]: e for e in emps}
    except Exception:
        return {}


def _get_work_assignments_map(svc):
    """Fetch all work assignments and return dict keyed by id."""
    try:
        works = svc.table("work_assignments").select("id, work_id, work_name").execute().data or []
        return {w["id"]: w for w in works}
    except Exception:
        return {}


def _get_supervisors_map(svc):
    """Fetch all active supervisors and return dict keyed by id."""
    try:
        sups = svc.table("supervisors").select("id, full_name").eq("account_status", "active").execute().data or []
        return {s["id"]: s for s in sups}
    except Exception:
        return {}


def _attach_related_to_events(events, employees_map, works_map, supervisors_map):
    """Attach related employee, work, and supervisor data to each event dict."""
    for e in events:
        emp_id = e.get("employee_id")
        work_id = e.get("work_id")
        sup_id = e.get("supervisor_id")

        e["employees"] = employees_map.get(emp_id) if emp_id else None
        e["work_assignments"] = works_map.get(work_id) if work_id else None
        e["supervisors"] = supervisors_map.get(sup_id) if sup_id else None
    return events


@attendance_bp.route("/")
def attendance_list():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    employee_id = (request.args.get("employee") or "").strip()
    date_from = request.args.get("date_from")
    date_to = request.args.get("date_to")
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 15))

    try:
        query = svc.table("attendance_events").select("*")
        if search:
            # Can't search on joined table without FK; filter in Python instead
            pass
        if status:
            query = query.eq("verification_status", status)
        if employee_id:
            query = query.eq("employee_id", employee_id)
        if date_from:
            query = query.gte("timestamp", date_from)
        if date_to:
            query = query.lte("timestamp", date_to + "T23:59:59")

        count_res = svc.table("attendance_events").select("id", count="exact").execute()
        total = count_res.count or 0
        start = (page - 1) * per_page
        res = query.order("timestamp", desc=True).range(start, start + per_page - 1).execute()
        events = res.data or []

        # Fetch related data separately and merge
        employees_map = _get_employees_map(svc)
        works_map = _get_work_assignments_map(svc)
        supervisors_map = _get_supervisors_map(svc)
        events = _attach_related_to_events(events, employees_map, works_map, supervisors_map)

        # Apply search filter in Python (since we can't join)
        if search:
            search_lower = search.lower()
            filtered = []
            for e in events:
                emp = e.get("employees") or {}
                name = (emp.get("full_name") or "").lower()
                emp_id = (emp.get("employee_id") or "").lower()
                if search_lower in name or search_lower in emp_id:
                    filtered.append(e)
            events = filtered
            total = len(events)

    except Exception as exc:
        flash(f"Failed to load attendance: {exc}", "error")
        events = []
        total = 0

    total_pages = max((total + per_page - 1) // per_page, 1)

    # Employees for filter dropdown
    try:
        employees = svc.table("employees").select("id, employee_id, full_name").order("full_name").execute().data or []
    except Exception:
        employees = []

    return render_template(
        "attendance/list.html",
        events=events,
        employees=employees,
        search=search,
        status=status,
        employee=employee_id,
        date_from=date_from,
        date_to=date_to,
        page=page,
        per_page=per_page,
        total=total,
        total_pages=total_pages,
    )


@attendance_bp.route("/dashboard")
def dashboard():
    """Attendance dashboard with KPIs."""
    svc = _service()
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    stats = {}

    try:
        res = svc.table("employees").select("id", count="exact").eq("employment_status", "active").execute()
        stats["active_employees"] = res.count or 0
    except Exception:
        stats["active_employees"] = 0

    try:
        res = svc.table("attendance_events").select("id", count="exact").eq("attendance_type", "login").gte("timestamp", today.isoformat()).execute()
        stats["present_today"] = res.count or 0
    except Exception:
        stats["present_today"] = 0

    try:
        res = svc.table("attendance_events").select("id", count="exact").eq("attendance_type", "logout").gte("timestamp", today.isoformat()).execute()
        stats["logged_out_today"] = res.count or 0
    except Exception:
        stats["logged_out_today"] = 0

    stats["absent_today"] = max(stats["active_employees"] - stats["present_today"], 0)
    stats["incomplete_today"] = max(stats["present_today"] - stats["logged_out_today"], 0)

    try:
        res = svc.table("attendance_events").select("id", count="exact").eq("verification_status", "exception").execute()
        stats["exceptions"] = res.count or 0
    except Exception:
        stats["exceptions"] = 0

    # Daily trend (last 7 days)
    try:
        res = svc.table("attendance_events").select("timestamp", "attendance_type").gte("timestamp", (today - timedelta(days=6)).isoformat()).execute()
        events = res.data or []
        daily = defaultdict(int)
        for e in events:
            ts = e.get("timestamp")
            if ts:
                key = ts[:10]
                daily[key] += 1
        stats["daily_trend"] = {
            "labels": sorted(daily.keys()),
            "data": [daily[k] for k in sorted(daily.keys())],
        }
    except Exception:
        stats["daily_trend"] = {"labels": [], "data": []}

    return render_template("attendance/dashboard.html", stats=stats)


@attendance_bp.route("/live")
def live():
    """Live attendance - recent events from supervisors."""
    svc = _service()
    try:
        res = svc.table("attendance_events").select("*").order("timestamp", desc=True).limit(50).execute()
        events = res.data or []

        # Attach related data
        employees_map = _get_employees_map(svc)
        works_map = _get_work_assignments_map(svc)
        supervisors_map = _get_supervisors_map(svc)
        events = _attach_related_to_events(events, employees_map, works_map, supervisors_map)
    except Exception:
        events = []
    return render_template("attendance/live.html", events=events)


@attendance_bp.route("/login-records")
def login_records():
    """Login records only."""
    svc = _service()
    try:
        res = svc.table("attendance_events").select("*").eq("attendance_type", "login").order("timestamp", desc=True).execute()
        events = res.data or []

        employees_map = _get_employees_map(svc)
        works_map = _get_work_assignments_map(svc)
        supervisors_map = _get_supervisors_map(svc)
        events = _attach_related_to_events(events, employees_map, works_map, supervisors_map)
    except Exception:
        events = []
    return render_template("attendance/login_records.html", events=events)


@attendance_bp.route("/logout-records")
def logout_records():
    """Logout records only."""
    svc = _service()
    try:
        res = svc.table("attendance_events").select("*").eq("attendance_type", "logout").order("timestamp", desc=True).execute()
        events = res.data or []

        employees_map = _get_employees_map(svc)
        works_map = _get_work_assignments_map(svc)
        supervisors_map = _get_supervisors_map(svc)
        events = _attach_related_to_events(events, employees_map, works_map, supervisors_map)
    except Exception:
        events = []
    return render_template("attendance/logout_records.html", events=events)


@attendance_bp.route("/<event_id>")
def view(event_id):
    svc = _service()
    try:
        event = svc.table("attendance_events").select("*").eq("id", event_id).single().execute().data
    except Exception as exc:
        flash(f"Attendance record not found: {exc}", "error")
        return redirect(url_for("attendance.attendance_list"))

    # Attach related data
    employees_map = _get_employees_map(svc)
    works_map = _get_work_assignments_map(svc)
    supervisors_map = _get_supervisors_map(svc)
    event = _attach_related_to_events([event], employees_map, works_map, supervisors_map)[0]

    # Photo signed URL
    photo_url = None
    if event.get("photo_path"):
        try:
            signed = svc.storage.from_("attendance-photos").create_signed_url(event["photo_path"], 3600)
            photo_url = signed.get("signedURL") or signed.get("signedUrl")
        except Exception:
            photo_url = None

    return render_template("attendance/view.html", event=event, photo_url=photo_url)


@attendance_bp.route("/<event_id>/delete", methods=["POST"])
def delete(event_id):
    """Delete one attendance event.

    Its attendance_adjustments rows cascade away in the database. The derived
    attendance_sessions row is then re-synced so working hours no longer
    counts a session whose source event is gone.
    """
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase is not configured."}), 500

    try:
        svc.table("attendance_events").select("id").eq("id", event_id).single().execute()
    except Exception:
        return jsonify({"success": False, "error": "Attendance record not found."}), 404

    try:
        svc.table("attendance_events").delete().eq("id", event_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    # Keep derived working hours consistent with the events we just changed.
    sync_sessions(svc)

    return jsonify({"success": True})


@attendance_bp.route("/adjust", methods=["POST"])
def adjust():
    """Admin correction of an attendance record (immutable original stored)."""
    svc = _service()
    form = request.form
    event_id = form.get("event_id")
    original_timestamp = form.get("original_timestamp")
    corrected_timestamp = form.get("corrected_timestamp")
    reason = form.get("reason")

    if not all([event_id, original_timestamp, corrected_timestamp, reason]):
        return jsonify({"success": False, "error": "All fields are required"}), 400

    try:
        # Fetch original
        event = svc.table("attendance_events").select("*").eq("id", event_id).single().execute().data
        if not event:
            return jsonify({"success": False, "error": "Event not found"}), 404

        # Insert adjustment record
        svc.table("attendance_adjustments").insert({
            "attendance_event_id": event_id,
            "original_timestamp": original_timestamp,
            "corrected_timestamp": corrected_timestamp,
            "reason": reason,
            "admin_id": get_current_profile_id(svc),
            "created_at": datetime.utcnow().isoformat(),
        }).execute()

        # Update the event timestamp
        svc.table("attendance_events").update({
            "timestamp": corrected_timestamp,
            "adjusted": True,
            "adjusted_by": get_current_profile_id(svc),
            "adjusted_at": datetime.utcnow().isoformat(),
        }).eq("id", event_id).execute()

        # Audit log
        svc.table("audit_logs").insert({
            "action": "attendance_correction",
            "entity_type": "attendance_events",
            "entity_id": event_id,
            "user_id": get_current_profile_id(svc),
            "details": {"original": original_timestamp, "corrected": corrected_timestamp, "reason": reason},
            "created_at": datetime.utcnow().isoformat(),
        }).execute()

        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@attendance_bp.route("/exceptions")
def exceptions():
    """Attendance exception management (missing logout, failed biometric, etc.)"""
    svc = _service()
    try:
        res = svc.table("attendance_events").select("*").eq("verification_status", "exception").order("timestamp", desc=True).execute()
        exceptions = res.data or []

        employees_map = _get_employees_map(svc)
        works_map = _get_work_assignments_map(svc)
        supervisors_map = _get_supervisors_map(svc)
        exceptions = _attach_related_to_events(exceptions, employees_map, works_map, supervisors_map)
    except Exception as exc:
        flash(f"Failed to load exceptions: {exc}", "error")
        exceptions = []
    return render_template("attendance/exceptions.html", exceptions=exceptions)


@attendance_bp.route("/export/excel")
def export_excel():
    svc = _service()
    try:
        res = svc.table("attendance_events").select("*").order("timestamp", desc=True).execute()
        events = res.data or []

        employees_map = _get_employees_map(svc)
    except Exception as exc:
        flash(f"Export failed: {exc}", "error")
        return redirect(url_for("attendance.attendance_list"))

    import openpyxl
    from flask import make_response, request
    import io
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Attendance"
    headers = ["Employee ID", "Employee Name", "Work ID", "Type", "Timestamp", "Photo", "Verification Status", "Location"]
    ws.append(headers)
    for e in events:
        emp = employees_map.get(e.get("employee_id")) if e.get("employee_id") else {}
        ws.append([emp.get("employee_id", ""), emp.get("full_name", ""), e.get("work_id"), e.get("attendance_type"),
                   e.get("timestamp"), e.get("photo_path"), e.get("verification_status"), e.get("location")])
    # Save to BytesIO buffer instead of filename
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    response = make_response(buf.read())
    response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    response.headers["Content-Disposition"] = "attachment; filename=workzone_attendance.xlsx"
    return response


def session_user_id():
    from flask import session
    u = session.get("user")
    return u.get("id") if u else None
