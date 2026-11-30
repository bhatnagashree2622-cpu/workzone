"""
WORKZONE - Employee Reports Routes
Generate, view, save, export employee reports.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from datetime import datetime
import uuid
from backend.services.pdf_service import generate_employee_report_pdf
from backend.utils.auth_helpers import get_current_profile_id
from backend.utils.attendance_sync import sync_sessions


def _get_supervisors_map(svc):
    """Fetch all active supervisors and return dict keyed by id."""
    try:
        sups = svc.table("supervisors").select("id, full_name").eq("account_status", "active").execute().data or []
        return {s["id"]: s for s in sups}
    except Exception:
        return {}


def _attach_supervisor_name(works, supervisors_map):
    """Attach supervisor full_name to each work dict for template rendering."""
    for w in works:
        sup_id = w.get("supervisor_id")
        if sup_id and sup_id in supervisors_map:
            w["supervisors"] = {"full_name": supervisors_map[sup_id]["full_name"]}
        else:
            w["supervisors"] = None
    return works

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _service():
    return current_app.supabase_service


def _gen_report_id():
    return "RPT" + datetime.utcnow().strftime("%Y%m%d") + uuid.uuid4().hex[:4].upper()


@reports_bp.route("/")
def index():
    return redirect(url_for("reports.report_centre"))


@reports_bp.route("/centre")
def report_centre():
    """Report centre with category cards."""
    return render_template("reports/centre.html")


@reports_bp.route("/attendance")
def attendance_report():
    """Attendance report generator."""
    svc = _service()
    try:
        employees = svc.table("employees").select("id, employee_id, full_name").eq("employment_status", "active").order("full_name").execute().data or []
    except Exception:
        employees = []
    return render_template("reports/attendance.html", employees=employees)


@reports_bp.route("/work")
def work_report():
    """Work assignment report generator."""
    svc = _service()
    try:
        res = svc.table("work_assignments").select("*").order("created_at", desc=True).execute()
        works = res.data or []
    except Exception:
        works = []

    # Attach supervisor names
    supervisors_map = _get_supervisors_map(svc)
    works = _attach_supervisor_name(works, supervisors_map)
    return render_template("reports/work.html", works=works)


@reports_bp.route("/supervisor")
def supervisor_report():
    """Supervisor report generator."""
    svc = _service()
    try:
        supervisors = svc.table("supervisors").select("*").order("full_name").execute().data or []
    except Exception:
        supervisors = []
    return render_template("reports/supervisor.html", supervisors=supervisors)


@reports_bp.route("/salary")
def salary_report():
    """Salary report generator."""
    svc = _service()
    try:
        bills = svc.table("salary_bills").select("*, employees(*)").order("generated_at", desc=True).execute().data or []
    except Exception:
        bills = []
    return render_template("reports/salary.html", bills=bills)


@reports_bp.route("/generate", methods=["GET", "POST"])
def generate():
    svc = _service()
    # Derived table: pair raw attendance events before the working-hours maths.
    sync_sessions(svc)
    if request.method == "POST":
        form = request.form
        employee_id = form.get("employee_id")
        start_date = form.get("start_date")
        end_date = form.get("end_date")
        report_type = form.get("report_type", "summary")

        if not all([employee_id, start_date, end_date]):
            flash("Employee and date range are required.", "error")
            return redirect(url_for("reports.generate"))

        try:
            # Employee
            emp = svc.table("employees").select("*").eq("id", employee_id).single().execute().data

            # Attendance
            att = svc.table("attendance_events").select("attendance_type, timestamp, verification_status").eq("employee_id", employee_id).gte("timestamp", start_date).lte("timestamp", end_date + "T23:59:59").execute().data or []
            present = sum(1 for e in att if e.get("attendance_type") == "login")
            absent = sum(1 for e in att if e.get("attendance_type") == "logout" and e.get("verification_status") != "present")
            incomplete = sum(1 for e in att if e.get("verification_status") == "exception")

            # Working hours
            sessions = svc.table("attendance_sessions").select("login_time, logout_time").eq("employee_id", employee_id).gte("login_time", start_date).lte("login_time", end_date + "T23:59:59").execute().data or []
            total_hours = 0.0
            for s in sessions:
                if s.get("login_time") and s.get("logout_time"):
                    try:
                        total_hours += (datetime.fromisoformat(s["logout_time"]) - datetime.fromisoformat(s["login_time"])).total_seconds() / 3600.0
                    except Exception:
                        pass

            # Work performance
            works = svc.table("work_assignment_employees").select("*, work_assignments(*)").eq("employee_id", employee_id).execute().data or []
            total_assigned = len(works)
            completed = sum(1 for w in works if w.get("work_assignments", {}).get("status") == "completed")
            pending = sum(1 for w in works if w.get("work_assignments", {}).get("status") in ("assigned", "accepted", "in_progress"))

            # Salary
            bills = svc.table("salary_bill_items").select("*, salary_bills(*)").eq("employee_id", employee_id).execute().data or []
            total_payable = sum(float((b.get("salary_bills") or {}).get("final_amount") or 0) for b in bills)

            report_id = _gen_report_id()
            report_data = {
                "report_id": report_id,
                "employee_id": employee_id,
                "start_date": start_date,
                "end_date": end_date,
                "report_type": report_type,
                "generated_by": get_current_profile_id(svc),
                "generated_at": datetime.utcnow().isoformat(),
                "status": "generated",
                "data_summary": {
                    "present_days": present,
                    "absent_days": absent,
                    "incomplete": incomplete,
                    "total_hours": round(total_hours, 2),
                    "total_assigned": total_assigned,
                    "completed": completed,
                    "pending": pending,
                    "completion_percentage": round((completed / total_assigned * 100) if total_assigned else 0, 2),
                    "total_payable": round(total_payable, 2),
                },
            }

            res = svc.table("employee_reports").insert(report_data).execute()
            report = res.data[0] if res.data else None

            flash(f"Employee report {report_id} generated.", "success")
            return redirect(url_for("reports.view", report_id=report["id"]))
        except Exception as exc:
            flash(f"Failed to generate report: {exc}", "error")

    try:
        employees = svc.table("employees").select("id, employee_id, full_name").eq("employment_status", "active").order("full_name").execute().data or []
    except Exception:
        employees = []

    return render_template("reports/generate.html", employees=employees)


@reports_bp.route("/<report_id>")
def view(report_id):
    svc = _service()
    try:
        report = svc.table("employee_reports").select("*, employees(*)").eq("id", report_id).single().execute().data
    except Exception as exc:
        flash(f"Report not found: {exc}", "error")
        return redirect(url_for("reports.report_history"))

    pdf_url = None
    if report.get("pdf_path"):
        try:
            signed = svc.storage.from_("generated-reports").create_signed_url(report["pdf_path"], 3600)
            pdf_url = signed.get("signedURL") or signed.get("signedUrl")
        except Exception:
            pdf_url = None

    return render_template("reports/view.html", report=report, pdf_url=pdf_url)


@reports_bp.route("/history")
def report_history():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 10))

    try:
        query = svc.table("employee_reports").select("*, employees(full_name, employee_id)")
        if search:
            query = query.ilike("employees.full_name", f"%{search}%")
        count_res = svc.table("employee_reports").select("id", count="exact").execute()
        total = count_res.count or 0
        start = (page - 1) * per_page
        res = query.order("generated_at", desc=True).range(start, start + per_page - 1).execute()
        reports = res.data or []
    except Exception as exc:
        flash(f"Failed to load reports: {exc}", "error")
        reports = []
        total = 0

    total_pages = max((total + per_page - 1) // per_page, 1)
    return render_template("reports/history.html", reports=reports, search=search,
                           page=page, per_page=per_page, total=total, total_pages=total_pages)


@reports_bp.route("/<report_id>/delete", methods=["POST"])
def delete(report_id):
    """Delete a saved employee report from history (leaf table, no FKs out)."""
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase is not configured."}), 500

    try:
        svc.table("employee_reports").select("id").eq("id", report_id).single().execute()
    except Exception:
        return jsonify({"success": False, "error": "Report not found."}), 404

    try:
        svc.table("employee_reports").delete().eq("id", report_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    return jsonify({"success": True})


@reports_bp.route("/<report_id>/generate-pdf", methods=["POST"])
def generate_pdf(report_id):
    svc = _service()
    try:
        report = svc.table("employee_reports").select("*, employees(*)").eq("id", report_id).single().execute().data
        if not report:
            flash("Report not found.", "error")
            return redirect(url_for("reports.report_history"))
        employee = report.get("employees") or {}
        company = {}
        try:
            comp = svc.table("company_settings").select("*").limit(1).execute().data
            company = comp[0] if comp else {}
        except Exception:
            company = {}

        summary = report.get("data_summary") or {}
        pdf_bytes = generate_employee_report_pdf(report, employee, company, summary)
        path = f"generated-reports/{report_id}.pdf"
        # Delete existing file first to avoid 409 Conflict
        try:
            svc.storage.from_("generated-reports").delete([path])
        except Exception:
            pass
        svc.storage.from_("generated-reports").upload(path, pdf_bytes, {"content-type": "application/pdf"})
        svc.table("employee_reports").update({"pdf_path": path}).eq("id", report_id).execute()
        flash("Employee report PDF generated.", "success")
    except Exception as exc:
        flash(f"PDF generation failed: {exc}", "error")
    return redirect(url_for("reports.view", report_id=report_id))


@reports_bp.route("/<report_id>/download-pdf")
def download_pdf(report_id):
    svc = _service()
    try:
        report = svc.table("employee_reports").select("pdf_path").eq("id", report_id).single().execute().data
        path = report.get("pdf_path") if report else None
        if not path:
            flash("No PDF available. Generate it first.", "error")
            return redirect(url_for("reports.view", report_id=report_id))
        signed = svc.storage.from_("generated-reports").create_signed_url(path, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        return redirect(url)
    except Exception as exc:
        flash(f"Download failed: {exc}", "error")
        return redirect(url_for("reports.report_history"))
