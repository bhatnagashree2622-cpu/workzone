"""
WORKZONE - Working Hours Management Routes
Employee-wise working hours, durations, totals, exports.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from datetime import datetime, timedelta
from collections import defaultdict
import uuid

from backend.utils.attendance_sync import sync_sessions

working_hours_bp = Blueprint("working_hours", __name__, url_prefix="/working-hours")


@working_hours_bp.before_request
def _sync_sessions_first():
    """Pair raw attendance events into sessions before any page reads them.

    attendance_sessions is a DERIVED table - see backend/utils/attendance_sync.
    Without this, every working-hours page rendered "No sessions found" even
    though login/logout events existed. Failures are swallowed so a transient
    Supabase error still renders the page.
    """
    sync_sessions(_service())


def _service():
    return current_app.supabase_service


def _get_employees_map(svc):
    """Fetch all employees and return dict keyed by id."""
    try:
        emps = svc.table("employees").select("id, employee_id, full_name, department").execute().data or []
        return {e["id"]: e for e in emps}
    except Exception:
        return {}


def _attach_employee_to_sessions(sessions, employees_map):
    """Attach employee data to each session dict."""
    for s in sessions:
        emp_id = s.get("employee_id")
        s["employees"] = employees_map.get(emp_id) if emp_id else None
    return sessions


@working_hours_bp.route("/")
def working_hours_list():
    svc = _service()
    employee = (request.args.get("employee") or "").strip()
    department = (request.args.get("department") or "").strip()
    supervisor = (request.args.get("supervisor") or "").strip()
    date_from = request.args.get("date_from")
    date_to = request.args.get("date_to")

    try:
        query = svc.table("attendance_sessions").select("*")
        if employee:
            query = query.eq("employee_id", employee)
        if department:
            query = query.eq("department", department)
        if supervisor:
            query = query.eq("supervisor_id", supervisor)
        if date_from:
            query = query.gte("login_time", date_from)
        if date_to:
            query = query.lte("login_time", date_to + "T23:59:59")

        res = query.order("login_time", desc=True).execute()
        sessions = res.data or []

        # Attach employee data
        employees_map = _get_employees_map(svc)
        sessions = _attach_employee_to_sessions(sessions, employees_map)
    except Exception as exc:
        flash(f"Failed to load working hours: {exc}", "error")
        sessions = []

    # Compute durations
    total_hours = 0.0
    for s in sessions:
        login = s.get("login_time")
        logout = s.get("logout_time")
        if login and logout:
            try:
                t1 = datetime.fromisoformat(login)
                t2 = datetime.fromisoformat(logout)
                dur = (t2 - t1).total_seconds() / 3600.0
                if dur > 0:
                    s["duration_hours"] = round(dur, 2)
                    total_hours += dur
                else:
                    s["duration_hours"] = 0.0
            except Exception:
                s["duration_hours"] = 0.0
        else:
            s["duration_hours"] = None  # incomplete

    # Dropdowns
    try:
        employees = svc.table("employees").select("id, employee_id, full_name, department").order("full_name").execute().data or []
        departments = list({e.get("department") for e in employees if e.get("department")})
        supervisors = svc.table("supervisors").select("id, supervisor_id, full_name").eq("account_status", "active").execute().data or []
    except Exception:
        employees, departments, supervisors = [], [], []

    # Detail view if employee + date selected
    detail = None
    if employee and request.args.get("date"):
        detail = _get_session_detail(svc, employee, request.args.get("date"))

    return render_template(
        "working_hours/list.html",
        sessions=sessions,
        total_hours=round(total_hours, 2),
        employees=employees,
        departments=sorted([d for d in departments if d]),
        supervisors=supervisors,
        employee=employee,
        department=department,
        supervisor=supervisor,
        date_from=date_from,
        date_to=date_to,
        detail=detail,
    )


def _get_session_detail(svc, employee_id, date_str):
    try:
        start = f"{date_str}T00:00:00"
        end = f"{date_str}T23:59:59"
        res = svc.table("attendance_events").select("*").eq("employee_id", employee_id).gte("timestamp", start).lte("timestamp", end).order("timestamp").execute()
        events = res.data or []

        # Attach employee data
        employees_map = _get_employees_map(svc)
        events = _attach_employee_to_sessions(events, employees_map)
    except Exception:
        events = []
    return {"date": date_str, "events": events}


@working_hours_bp.route("/totals")
def totals():
    """Aggregate totals: daily, weekly, monthly, employee, department."""
    svc = _service()
    employee = request.args.get("employee")
    date_from = request.args.get("date_from")
    date_to = request.args.get("date_to")

    try:
        query = svc.table("attendance_sessions").select("*")
        if employee:
            query = query.eq("employee_id", employee)
        if date_from:
            query = query.gte("login_time", date_from)
        if date_to:
            query = query.lte("login_time", date_to + "T23:59:59")
        res = query.execute()
        sessions = res.data or []
    except Exception:
        sessions = []

    daily = defaultdict(float)
    weekly = defaultdict(float)
    monthly = defaultdict(float)
    employee_totals = defaultdict(float)
    department_totals = defaultdict(float)

    # Fetch employees for department lookup
    employees_map = _get_employees_map(svc)

    for s in sessions:
        login = s.get("login_time")
        logout = s.get("logout_time")
        if not (login and logout):
            continue
        try:
            t1 = datetime.fromisoformat(login)
            t2 = datetime.fromisoformat(logout)
            dur = (t2 - t1).total_seconds() / 3600.0
            if dur <= 0:
                continue
            day = t1.strftime("%Y-%m-%d")
            week = t1.strftime("%G-W%V")
            month = t1.strftime("%Y-%m")
            emp = employees_map.get(s.get("employee_id")) or {}
            eid = emp.get("employee_id", "unknown")
            dept = emp.get("department", "unassigned")
            daily[day] += dur
            weekly[week] += dur
            monthly[month] += dur
            employee_totals[eid] += dur
            department_totals[dept] += dur
        except Exception:
            continue

    return jsonify({
        "daily": dict(sorted(daily.items())),
        "weekly": dict(sorted(weekly.items())),
        "monthly": dict(sorted(monthly.items())),
        "employee_totals": dict(sorted(employee_totals.items())),
        "department_totals": dict(sorted(department_totals.items())),
    })


@working_hours_bp.route("/export/excel")
def export_excel():
    svc = _service()
    try:
        res = svc.table("attendance_sessions").select("*").order("login_time", desc=True).execute()
        sessions = res.data or []

        employees_map = _get_employees_map(svc)
    except Exception as exc:
        flash(f"Export failed: {exc}", "error")
        return redirect(url_for("working_hours.working_hours_list"))

    import openpyxl
    from io import BytesIO
    from flask import make_response
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Working Hours"
    headers = ["Employee ID", "Employee Name", "Date", "Work ID", "Login Time", "Logout Time", "Duration (hrs)", "Status"]
    ws.append(headers)
    for s in sessions:
        emp = employees_map.get(s.get("employee_id")) if s.get("employee_id") else {}
        login = s.get("login_time")
        logout = s.get("logout_time")
        dur = ""
        if login and logout:
            try:
                dur = round((datetime.fromisoformat(logout) - datetime.fromisoformat(login)).total_seconds() / 3600.0, 2)
            except Exception:
                dur = ""
        ws.append([emp.get("employee_id", ""), emp.get("full_name", ""), login[:10] if login else "",
                   s.get("work_id"), login, logout, dur, s.get("attendance_status")])
    # openpyxl serialises with .write(), which a Flask Response does not
    # implement (AttributeError: 'Response' object has no attribute 'write').
    # Save into an in-memory buffer first, then send the bytes.
    buffer = BytesIO()
    wb.save(buffer)
    response = make_response(buffer.getvalue())
    response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    response.headers["Content-Disposition"] = "attachment; filename=workzone_working_hours.xlsx"
    return response


@working_hours_bp.route("/daily")
def daily():
    """Daily working hours summary."""
    svc = _service()
    date_str = request.args.get("date")
    if not date_str:
        date_str = datetime.utcnow().strftime("%Y-%m-%d")

    try:
        res = svc.table("attendance_sessions").select("*").gte("login_time", f"{date_str}T00:00:00").lte("login_time", f"{date_str}T23:59:59").order("login_time").execute()
        sessions = res.data or []

        employees_map = _get_employees_map(svc)
        sessions = _attach_employee_to_sessions(sessions, employees_map)
    except Exception:
        sessions = []

    total = 0.0
    for s in sessions:
        if s.get("login_time") and s.get("logout_time"):
            try:
                t1 = datetime.fromisoformat(s["login_time"])
                t2 = datetime.fromisoformat(s["logout_time"])
                s["duration_hours"] = round((t2 - t1).total_seconds() / 3600.0, 2)
                total += s["duration_hours"]
            except Exception:
                s["duration_hours"] = 0.0
        else:
            s["duration_hours"] = None

    return render_template("working_hours/daily.html", sessions=sessions, date=date_str, total_hours=round(total, 2))


@working_hours_bp.route("/employee-wise")
def employee_wise():
    """Employee-wise working hours."""
    svc = _service()
    employee_id = request.args.get("employee")

    try:
        employees = svc.table("employees").select("id, employee_id, full_name, department").order("full_name").execute().data or []
    except Exception:
        employees = []

    stats = {}
    sessions = []
    if employee_id:
        try:
            res = svc.table("attendance_sessions").select("*").eq("employee_id", employee_id).order("login_time", desc=True).execute()
            sessions = res.data or []

            employees_map = _get_employees_map(svc)
            sessions = _attach_employee_to_sessions(sessions, employees_map)
        except Exception:
            sessions = []

        total = 0.0
        for s in sessions:
            if s.get("login_time") and s.get("logout_time"):
                try:
                    t1 = datetime.fromisoformat(s["login_time"])
                    t2 = datetime.fromisoformat(s["logout_time"])
                    dur = (t2 - t1).total_seconds() / 3600.0
                    s["duration_hours"] = round(dur, 2)
                    total += dur
                except Exception:
                    s["duration_hours"] = 0.0
            else:
                s["duration_hours"] = None
        stats["total_hours"] = round(total, 2)
        stats["session_count"] = len(sessions)

    return render_template("working_hours/employee_wise.html", employees=employees, sessions=sessions, stats=stats, employee_id=employee_id)


@working_hours_bp.route("/monthly")
def monthly():
    """Monthly working hours summary."""
    svc = _service()
    month = request.args.get("month")
    if not month:
        month = datetime.utcnow().strftime("%Y-%m")

    try:
        res = svc.table("attendance_sessions").select("*").gte("login_time", f"{month}-01").lte("login_time", f"{month}-31T23:59:59").execute()
        sessions = res.data or []

        employees_map = _get_employees_map(svc)
        sessions = _attach_employee_to_sessions(sessions, employees_map)
    except Exception:
        sessions = []

    by_employee = defaultdict(lambda: {"name": "", "hours": 0.0, "sessions": 0})
    total = 0.0
    for s in sessions:
        emp = s.get("employees") or {}
        eid = emp.get("employee_id", "unknown")
        name = emp.get("full_name", "Unknown")
        if s.get("login_time") and s.get("logout_time"):
            try:
                t1 = datetime.fromisoformat(s["login_time"])
                t2 = datetime.fromisoformat(s["logout_time"])
                dur = (t2 - t1).total_seconds() / 3600.0
                if dur > 0:
                    by_employee[eid]["hours"] += dur
                    by_employee[eid]["sessions"] += 1
                    by_employee[eid]["name"] = name
                    total += dur
            except Exception:
                pass

    return render_template("working_hours/monthly.html", sessions=sessions, by_employee=dict(by_employee), month=month, total_hours=round(total, 2))


@working_hours_bp.route("/overtime")
def overtime():
    """Overtime management."""
    svc = _service()
    try:
        res = svc.table("attendance_sessions").select("*").order("login_time", desc=True).execute()
        sessions = res.data or []

        employees_map = _get_employees_map(svc)
        sessions = _attach_employee_to_sessions(sessions, employees_map)
    except Exception:
        sessions = []

    overtime_records = []
    for s in sessions:
        if s.get("login_time") and s.get("logout_time"):
            try:
                t1 = datetime.fromisoformat(s["login_time"])
                t2 = datetime.fromisoformat(s["logout_time"])
                dur = (t2 - t1).total_seconds() / 3600.0
                ot = max(dur - 8, 0)
                if ot > 0:
                    emp = s.get("employees") or {}
                    overtime_records.append({
                        "employee": emp.get("full_name", "Unknown"),
                        "employee_id": emp.get("employee_id", "-"),
                        "date": s["login_time"][:10],
                        "regular_hours": round(min(dur, 8), 2),
                        "overtime_hours": round(ot, 2),
                        "total_hours": round(dur, 2),
                    })
            except Exception:
                pass

    return render_template("working_hours/overtime.html", overtime_records=overtime_records)
