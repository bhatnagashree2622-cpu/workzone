"""
WORKZONE - Admin Dashboard Routes
Real-time statistics and charts computed from Supabase.
"""
from flask import Blueprint, render_template, request, jsonify, flash, current_app, url_for
from datetime import datetime, timedelta
from collections import defaultdict

from backend.utils.attendance_sync import sync_sessions

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


def _service():
    return current_app.supabase_service


def _parse_range():
    """Parse dashboard filter: today | week | month | custom"""
    range_type = request.args.get("range", "today")
    start = request.args.get("start")
    end = request.args.get("end")
    now = datetime.utcnow()
    if range_type == "week":
        start_dt = now - timedelta(days=7)
        end_dt = now
    elif range_type == "month":
        start_dt = now - timedelta(days=30)
        end_dt = now
    elif range_type == "custom" and start and end:
        start_dt = datetime.fromisoformat(start)
        end_dt = datetime.fromisoformat(end)
    else:
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = now
    return range_type, start_dt, end_dt


@dashboard_bp.route("/")
def index():
    svc = _service()
    # Derived table: pair raw attendance events before computing working hours.
    sync_sessions(svc)
    company_id = session_company_id()
    range_type, start_dt, end_dt = _parse_range()

    # --- Statistics (8 KPI Cards) -------------------------------------------
    stats = {}

    try:
        res = svc.table("employees").select("id", count="exact").execute()
        stats["total_employees"] = res.count or 0
    except Exception:
        stats["total_employees"] = 0

    try:
        res = svc.table("employees").select("id", count="exact").eq("employment_status", "active").execute()
        stats["active_employees"] = res.count or 0
    except Exception:
        stats["active_employees"] = 0

    try:
        res = svc.table("employees").select("id", count="exact").eq("employment_status", "inactive").execute()
        stats["inactive_employees"] = res.count or 0
    except Exception:
        stats["inactive_employees"] = 0

    try:
        res = svc.table("supervisors").select("id", count="exact").eq("account_status", "active").execute()
        stats["total_supervisors"] = res.count or 0
    except Exception:
        stats["total_supervisors"] = 0

    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    try:
        res = svc.table("work_assignments").select("id", count="exact").gte("work_date", today.isoformat()).execute()
        stats["today_assigned_work"] = res.count or 0
    except Exception:
        stats["today_assigned_work"] = 0

    try:
        res = svc.table("work_assignments").select("id", count="exact").eq("status", "completed").execute()
        stats["completed_work"] = res.count or 0
    except Exception:
        stats["completed_work"] = 0

    try:
        res = svc.table("work_assignments").select("id", count="exact").in_("status", ["assigned", "accepted", "in_progress"]).execute()
        stats["pending_work"] = res.count or 0
    except Exception:
        stats["pending_work"] = 0

    try:
        res = svc.table("attendance_events").select("id", count="exact").eq("attendance_type", "login").gte("timestamp", today.isoformat()).execute()
        stats["present_employees"] = res.count or 0
    except Exception:
        stats["present_employees"] = 0

    stats["absent_employees"] = max(stats["active_employees"] - stats["present_employees"], 0)

    # Today's working hours
    try:
        res = svc.table("attendance_sessions").select("login_time, logout_time").gte("login_time", today.isoformat()).execute()
        sessions = res.data or []
        total_hours = 0.0
        for s in sessions:
            if s.get("login_time") and s.get("logout_time"):
                try:
                    t1 = datetime.fromisoformat(s["login_time"])
                    t2 = datetime.fromisoformat(s["logout_time"])
                    total_hours += (t2 - t1).total_seconds() / 3600.0
                except Exception:
                    pass
        stats["today_working_hours"] = round(total_hours, 2)
    except Exception:
        stats["today_working_hours"] = 0.0

    # Monthly salary expense
    stats["monthly_salary_expense"] = 0.0
    stats["pending_salary_bills"] = 0.0
    try:
        res = svc.table("salary_bills").select("final_amount", "payment_status").execute()
        bills = res.data or []
        total = sum(float(b.get("final_amount") or 0) for b in bills)
        pending = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") != "paid")
        stats["monthly_salary_expense"] = round(total, 2)
        stats["pending_salary_bills"] = round(pending, 2)
    except Exception:
        pass

    # --- Charts -----------------------------------------------------------
    charts = _build_charts(svc, start_dt, end_dt)

    # --- Recent sections --------------------------------------------------
    recent = _recent_sections(svc)

    # --- Quick actions ----------------------------------------------------
    quick_actions = [
        {"label": "Add Employee", "icon": "bi-person-plus", "href": url_for("employees.add"), "color": "bg-blue"},
        {"label": "Assign Work", "icon": "bi-box", "href": url_for("work.work_list"), "color": "bg-info"},
        {"label": "Add Supervisor", "icon": "bi-person-badge", "href": url_for("supervisors.add"), "color": "bg-success"},
        {"label": "Generate Salary", "icon": "bi-currency-rupee", "href": url_for("salary.generate"), "color": "bg-warning"},
        {"label": "Create Report", "icon": "bi-graph-up", "href": url_for("reports.generate"), "color": "bg-navy"},
    ]

    return render_template(
        "dashboard.html",
        stats=stats,
        charts=charts,
        recent=recent,
        quick_actions=quick_actions,
        range_type=range_type,
        start=start_dt.isoformat(),
        end=end_dt.isoformat(),
    )


def _build_charts(svc, start_dt, end_dt):
    charts = {}

    # Monthly attendance (last 12 months).
    #
    # Deliberately NOT filtered by the page's range selector: bucketing a
    # one-day "Today" window by month produced an empty chart ("No attendance
    # data yet") on every day nobody had logged in - which was most days. The
    # line chart is a 12-month trend, so it gets a fixed 12-month window.
    now = datetime.utcnow()
    window_start = (now - timedelta(days=365)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    try:
        res = svc.table("attendance_events").select("timestamp", "attendance_type").gte("timestamp", window_start.isoformat()).lte("timestamp", now.isoformat()).execute()
        events = res.data or []
        monthly = defaultdict(int)
        for e in events:
            ts = e.get("timestamp")
            if ts:
                key = ts[:7]
                monthly[key] += 1
        charts["monthly_attendance"] = {
            "labels": sorted(monthly.keys()),
            "data": [monthly[k] for k in sorted(monthly.keys())],
        }
    except Exception:
        charts["monthly_attendance"] = {"labels": [], "data": []}

    # Work status distribution
    try:
        res = svc.table("work_assignments").select("status").execute()
        works = res.data or []
        status_count = defaultdict(int)
        for w in works:
            status_count[w.get("status", "draft")] += 1
        charts["work_status"] = {
            "labels": list(status_count.keys()),
            "data": list(status_count.values()),
        }
    except Exception:
        charts["work_status"] = {"labels": [], "data": []}

    # Department-wise employee count
    try:
        res = svc.table("employees").select("department").execute()
        emps = res.data or []
        dept_count = defaultdict(int)
        for e in emps:
            dept_count[e.get("department", "Unassigned")] += 1
        charts["department_count"] = {
            "labels": list(dept_count.keys()),
            "data": list(dept_count.values()),
        }
    except Exception:
        charts["department_count"] = {"labels": [], "data": []}

    # Salary by status (paid vs pending)
    try:
        res = svc.table("salary_bills").select("payment_status", "final_amount").execute()
        bills = res.data or []
        paid = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") == "paid")
        pending = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") != "paid")
        charts["salary_status"] = {
            "labels": ["Paid", "Pending"],
            "data": [round(paid, 2), round(pending, 2)],
        }
    except Exception:
        charts["salary_status"] = {"labels": [], "data": []}

    return charts


def _recent_sections(svc):
    recent = {}

    try:
        res = svc.table("work_assignments").select("*").order("created_at", desc=True).limit(5).execute()
        recent["assignments"] = res.data or []
    except Exception:
        recent["assignments"] = []

    try:
        res = svc.table("attendance_events").select("*").order("timestamp", desc=True).limit(5).execute()
        recent["attendance"] = res.data or []
    except Exception:
        recent["attendance"] = []

    try:
        res = svc.table("employees").select("*").order("created_at", desc=True).limit(5).execute()
        recent["employees"] = res.data or []
    except Exception:
        recent["employees"] = []

    try:
        res = svc.table("salary_bills").select("*").order("created_at", desc=True).limit(5).execute()
        recent["bills"] = res.data or []
    except Exception:
        recent["bills"] = []

    return recent


def session_company_id():
    from flask import session
    return session.get("company_id")
