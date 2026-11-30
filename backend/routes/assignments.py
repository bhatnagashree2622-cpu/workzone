"""
WORKZONE - Work Assignment Routes
Create, list, view, edit work assignments and assign multiple employees.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, session
from datetime import datetime
import uuid
from backend.utils.auth_helpers import get_current_profile_id, get_current_company_id
from backend.utils.work_history import WORK_STATUSES, record_status_change
from backend.utils.uploads import validate_and_read, safe_display_name

assignments_bp = Blueprint("assignments", __name__, url_prefix="/assignments")


def _service():
    return current_app.supabase_service


def _gen_work_id():
    return "WK" + uuid.uuid4().hex[:8].upper()


@assignments_bp.route("/")
def assignments_list():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 10))

    # Build the query WITHOUT a PostgREST FK embed: `supervisors(full_name)`
    # makes the whole request fail if the relationship is not resolvable, and
    # the bare except then rendered "No work assignments found." for every
    # row - which is exactly why newly assigned work never showed up here.
    # Supervisor names are merged in Python instead (same approach as work.py).
    try:
        query = svc.table("work_assignments").select("*")
        count_query = svc.table("work_assignments").select("id", count="exact")
        if search:
            query = query.ilike("work_name", f"%{search}%")
            count_query = count_query.ilike("work_name", f"%{search}%")
        if status:
            query = query.eq("status", status)
            count_query = count_query.eq("status", status)

        total = count_query.execute().count or 0
        start = (page - 1) * per_page
        res = query.order("created_at", desc=True).range(start, start + per_page - 1).execute()
        assignments = res.data or []
    except Exception as exc:
        flash(f"Failed to load assignments: {exc}", "error")
        assignments = []
        total = 0

    # Attach supervisor names (Python merge - no join dependency).
    try:
        sups = (svc.table("supervisors").select("id, full_name").execute().data or [])
        sup_map = {s["id"]: s["full_name"] for s in sups}
    except Exception:
        sup_map = {}
    for a in assignments:
        sup_id = a.get("supervisor_id")
        a["supervisor_name"] = sup_map.get(sup_id) if sup_id else None

    # Assigned employees for the visible page (two plain queries - no FK embed).
    ids = [a["id"] for a in assignments]
    emp_names = {}
    if ids:
        try:
            rows = (svc.table("work_assignment_employees")
                    .select("work_id, employee_id")
                    .in_("work_id", ids).execute().data or [])
            emp_ids = sorted({r["employee_id"] for r in rows if r.get("employee_id")})
            names = {}
            if emp_ids:
                emps = (svc.table("employees").select("id, full_name")
                        .in_("id", emp_ids).execute().data or [])
                names = {e["id"]: e.get("full_name") for e in emps}
            for r in rows:
                emp_names.setdefault(r.get("work_id"), []).append(
                    names.get(r.get("employee_id")) or "—")
        except Exception:
            emp_names = {}
    for a in assignments:
        a["employee_names"] = emp_names.get(a["id"], [])

    total_pages = max((total + per_page - 1) // per_page, 1)

    return render_template(
        "assignments/list.html",
        assignments=assignments,
        search=search,
        status=status,
        page=page,
        per_page=per_page,
        total=total,
        total_pages=total_pages,
    )


@assignments_bp.route("/add", methods=["GET", "POST"])
def add():
    svc = _service()
    if request.method == "POST":
        form = request.form
        work_id = form.get("work_id") or _gen_work_id()

        # Determine status based on whether a supervisor is selected
        supervisor_id = form.get("supervisor_id") or None
        status = "assigned" if supervisor_id else "draft"

        work_data = {
            "work_id": work_id,
            "work_name": form.get("work_name"),
            "work_category": form.get("work_category"),
            "description": form.get("description"),
            "work_location": form.get("work_location"),
            "complete_address": form.get("complete_address"),
            "map_link": form.get("map_link"),
            "work_date": form.get("work_date") or None,
            "start_date": form.get("start_date") or None,
            "end_date": form.get("end_date") or None,
            "reporting_time": form.get("reporting_time") or None,
            "expected_completion_time": form.get("expected_completion_time") or None,
            "priority": form.get("priority", "medium"),
            "instructions": form.get("instructions"),
            "remarks": form.get("remarks"),
            "status": status,
            "supervisor_id": supervisor_id,
            # Same company scoping as work.add (was missing here, leaving
            # company_id NULL on every assignment created from this flow).
            "company_id": get_current_company_id(svc),
            "created_by": get_current_profile_id(svc),
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }

        selected_employees = request.form.getlist("selected_employees")
        if not selected_employees:
            flash("Please select at least one employee.", "error")
            return redirect(url_for("assignments.add"))

        try:
            # Insert work assignment
            work_res = svc.table("work_assignments").insert(work_data).execute()
            work = work_res.data[0] if work_res.data else None

            if not work:
                flash("Failed to create work assignment.", "error")
                return redirect(url_for("assignments.add"))

            # Insert employee assignments
            assignment_rows = []
            for emp_id in selected_employees:
                assignment_rows.append({
                    "work_id": work["id"],
                    "employee_id": emp_id,
                    "assigned_by": get_current_profile_id(svc),
                    "assigned_at": datetime.utcnow().isoformat(),
                })
            svc.table("work_assignment_employees").insert(assignment_rows).execute()

            # Notify supervisors (realtime + notifications table)
            _notify_assignment(svc, work, selected_employees)

            # Starting row of the status timeline
            record_status_change(svc, work["id"], None, work.get("status"),
                                 remarks="Work created")

            flash(f"Work {work['work_id']} assigned to {len(selected_employees)} employee(s).", "success")
            return redirect(url_for("assignments.view", work_id=work["id"]))
        except Exception as exc:
            flash(f"Failed to assign work: {exc}", "error")

    # GET - load employees + supervisors for selection
    try:
        employees = svc.table("employees").select("id, employee_id, full_name, designation, department, employment_status").eq("employment_status", "active").execute().data or []
    except Exception:
        employees = []

    try:
        supervisors = svc.table("supervisors").select("id, supervisor_id, full_name").eq("account_status", "active").execute().data or []
    except Exception:
        supervisors = []

    return render_template("assignments/add.html", employees=employees, supervisors=supervisors)


@assignments_bp.route("/<work_id>")
def view(work_id):
    svc = _service()
    try:
        work = svc.table("work_assignments").select("*").eq("id", work_id).single().execute().data
    except Exception as exc:
        flash(f"Work not found: {exc}", "error")
        return redirect(url_for("assignments.assignments_list"))

    # Assigned employees
    try:
        assigned = svc.table("work_assignment_employees").select("*, employees(*)").eq("work_id", work_id).execute().data or []
    except Exception:
        assigned = []

    # Documents
    try:
        docs = svc.table("work_documents").select("*").eq("work_id", work_id).order("uploaded_at", desc=True).execute().data or []
    except Exception:
        docs = []

    # Progress updates
    try:
        updates = svc.table("work_progress_updates").select("*, supervisors(full_name)").eq("work_id", work_id).order("created_at", desc=True).execute().data or []
    except Exception:
        updates = []

    # Status history timeline (read-only audit trail)
    try:
        history = (svc.table("work_status_history").select("*")
                   .eq("work_id", work_id)
                   .order("created_at", desc=True).execute().data or [])
        hist_error = None
    except Exception as exc:
        history = []
        hist_error = str(exc)

    # Merge actor names in Python - a PostgREST embed would fail the whole
    # query (and silently render an empty timeline) if the FK is missing.
    try:
        uids = sorted({h["updated_by"] for h in history if h.get("updated_by")})
        pmap = {}
        if uids:
            profs = (svc.table("profiles").select("id, full_name")
                     .in_("id", uids).execute().data or [])
            pmap = {p["id"]: p.get("full_name") for p in profs}
        for h in history:
            h["actor_name"] = (pmap.get(h.get("updated_by"))
                               or (h.get("updated_by_type") or "system").title())
    except Exception:
        for h in history:
            h["actor_name"] = (h.get("updated_by_type") or "system").title()

    return render_template("assignments/view.html",
                           work=work,
                           assigned=assigned,
                           documents=docs,
                           updates=updates,
                           history=history,
                           hist_error=hist_error)


@assignments_bp.route("/<work_id>/edit", methods=["GET", "POST"])
def edit(work_id):
    svc = _service()
    if request.method == "POST":
        form = request.form
        updates = {
            "work_name": form.get("work_name"),
            "work_category": form.get("work_category"),
            "description": form.get("description"),
            "work_location": form.get("work_location"),
            "complete_address": form.get("complete_address"),
            "map_link": form.get("map_link"),
            "work_date": form.get("work_date"),
            "start_date": form.get("start_date"),
            "end_date": form.get("end_date"),
            "reporting_time": form.get("reporting_time"),
            "expected_completion_time": form.get("expected_completion_time"),
            "priority": form.get("priority"),
            "instructions": form.get("instructions"),
            "remarks": form.get("remarks"),
            "updated_at": datetime.utcnow().isoformat(),
        }
        # Audit log for admin edits
        try:
            svc.table("work_assignments").update(updates).eq("id", work_id).execute()
            svc.table("audit_logs").insert({
                "action": "work_assignment_edited",
                "entity_type": "work_assignments",
                "entity_id": work_id,
                "user_id": get_current_profile_id(svc),
                "details": {"edited_fields": list(updates.keys())},
                "created_at": datetime.utcnow().isoformat(),
            }).execute()
            flash("Work assignment updated. Audit recorded.", "success")
            return redirect(url_for("assignments.view", work_id=work_id))
        except Exception as exc:
            flash(f"Update failed: {exc}", "error")

    try:
        work = svc.table("work_assignments").select("*").eq("id", work_id).single().execute().data
    except Exception as exc:
        flash(f"Work not found: {exc}", "error")
        return redirect(url_for("assignments.assignments_list"))

    return render_template("assignments/edit.html", work=work)


@assignments_bp.route("/<work_id>/documents", methods=["POST"])
def upload_document(work_id):
    svc = _service()
    file = request.files.get("file")
    if not file:
        return jsonify({"success": False, "error": "No file provided"}), 400

    # Extension allow-list + size limit + forced Content-Type
    ext, content_type, file_bytes, error = validate_and_read(
        file, extensions={"pdf", "jpg", "jpeg", "png"})
    if error:
        return jsonify({"success": False, "error": error}), 400
    if svc is None:
        return jsonify({"success": False, "error": "Supabase service client is not configured"}), 503

    path = f"work-documents/{work_id}/{uuid.uuid4().hex}.{ext}"

    try:
        svc.storage.from_("work-documents").upload(path, file_bytes, {"content-type": content_type})
        svc.table("work_documents").insert({
            "work_id": work_id,
            "file_name": safe_display_name(file.filename),
            "file_path": path,
            "file_size": len(file_bytes),
            "mime_type": content_type,
            "uploaded_by": get_current_profile_id(svc),
            "uploaded_at": datetime.utcnow().isoformat(),
        }).execute()
        return jsonify({"success": True, "file_path": path})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@assignments_bp.route("/<work_id>/documents/<path:file_path>/download")
def download_document(work_id, file_path):
    svc = _service()
    try:
        signed = svc.storage.from_("work-documents").create_signed_url(file_path, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        return redirect(url)
    except Exception as exc:
        flash(f"Download failed: {exc}", "error")
        return redirect(url_for("assignments.view", work_id=work_id))


@assignments_bp.route("/<work_id>/status", methods=["POST"])
def update_status(work_id):
    svc = _service()
    payload = request.json if request.is_json else None
    status = (payload or {}).get("status") if request.is_json else request.form.get("status")
    remarks = ((payload or {}).get("remarks") if request.is_json else request.form.get("remarks")) or None
    if status not in WORK_STATUSES:
        return jsonify({"success": False, "error": "Invalid status"}), 400
    if svc is None:
        return jsonify({"success": False, "error": "Supabase service client is not configured"}), 503

    # Current status for the history trail (fetched before the update)
    previous_status = None
    try:
        cur = svc.table("work_assignments").select("status").eq("id", work_id).single().execute().data
        previous_status = (cur or {}).get("status")
    except Exception:
        previous_status = None

    try:
        svc.table("work_assignments").update({"status": status, "updated_at": datetime.utcnow().isoformat()}).eq("id", work_id).execute()
        # Audit trail (service role -> trigger skips; record here instead)
        record_status_change(svc, work_id, previous_status, status, remarks=remarks)
        return jsonify({"success": True, "status": status})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@assignments_bp.route("/<work_id>/delete", methods=["POST"])
def delete(work_id):
    """Delete a work assignment.

    Child rows (work_assignment_employees, work_documents, work_status_history,
    work_progress_updates, daily_work_conditions) are removed by the database
    via `on delete cascade`.
    """
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase service client is not configured"}), 503

    try:
        work = svc.table("work_assignments").select("id, title, work_id") \
            .eq("id", work_id).single().execute().data
    except Exception:
        return jsonify({"success": False, "error": "Assignment not found."}), 404

    try:
        svc.table("work_assignments").delete().eq("id", work_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    try:
        user = session.get("user") or {}
        svc.table("audit_logs").insert({
            "user_id": user.get("id"),
            "user_type": "admin",
            "action": "assignment_deleted",
            "entity_type": "work_assignment",
            "entity_id": work_id,
            "details": {"title": work.get("title"), "work_id": work.get("work_id")},
        }).execute()
    except Exception:
        pass

    return jsonify({"success": True})


@assignments_bp.route("/export/excel")
def export_excel():
    svc = _service()
    try:
        res = svc.table("work_assignments").select("*").order("created_at", desc=True).execute()
        works = res.data or []
    except Exception as exc:
        flash(f"Export failed: {exc}", "error")
        return redirect(url_for("assignments.assignments_list"))

    import openpyxl
    from flask import make_response
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Work Assignments"
    headers = ["Work ID", "Work Name", "Category", "Location", "Work Date", "Reporting Time", "Priority", "Status", "Created By"]
    ws.append(headers)
    for w in works:
        ws.append([w.get("work_id"), w.get("work_name"), w.get("work_category"), w.get("work_location"),
                   w.get("work_date"), w.get("reporting_time"), w.get("priority"), w.get("status"), w.get("created_by")])
    response = make_response()
    wb.save(response)
    response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    response.headers["Content-Disposition"] = "attachment; filename=workzone_assignments.xlsx"
    return response


def _notify_assignment(svc, work, employee_ids):
    """Create notification records for supervisors of assigned employees."""
    try:
        # Fetch supervisors of assigned employees
        assigned = svc.table("work_assignment_employees").select("employee_id").eq("work_id", work["id"]).execute().data or []
        emp_ids = [a["employee_id"] for a in assigned]
        emps = svc.table("employees").select("id, assigned_supervisor").in_("id", emp_ids).execute().data or []
        sup_ids = list({e.get("assigned_supervisor") for e in emps if e.get("assigned_supervisor")})

        rows = []
        for sid in sup_ids:
            rows.append({
                "user_id": sid,
                "user_type": "supervisor",
                "title": "New Work Assignment",
                "message": f"New work '{work.get('work_name')}' ({work.get('work_id')}) has been assigned to your employees.",
                "type": "work_assignment",
                "entity_id": work["id"],
                "is_read": False,
                "created_at": datetime.utcnow().isoformat(),
            })
        if rows:
            svc.table("notifications").insert(rows).execute()
    except Exception:
        # Notifications are non-critical
        pass


def session_user_id():
    from flask import session
    u = session.get("user")
    return u.get("id") if u else None
