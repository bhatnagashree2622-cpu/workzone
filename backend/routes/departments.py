"""
WORKZONE - Department Management Routes
Add, list, view, edit departments and their employees.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from datetime import datetime
import uuid

departments_bp = Blueprint("departments", __name__, url_prefix="/departments")


def _service():
    return current_app.supabase_service


@departments_bp.route("/")
def departments_list():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    try:
        query = svc.table("departments").select("*, companies(name)")
        if search:
            query = query.ilike("name", f"%{search}%")
        if status:
            query = query.eq("is_active", status == "active")
        res = query.order("name", desc=False).execute()
        departments = res.data or []
    except Exception as exc:
        flash(f"Failed to load departments: {exc}", "error")
        departments = []

    # Add employee count per department
    for dept in departments:
        try:
            cnt = svc.table("employees").select("id", count="exact").eq("department", dept["name"]).execute()
            dept["employee_count"] = cnt.count or 0
        except Exception:
            dept["employee_count"] = 0

    return render_template("departments/list.html", departments=departments, search=search, status=status)


@departments_bp.route("/add", methods=["GET", "POST"])
def add():
    svc = _service()
    if request.method == "POST":
        form = request.form
        data = {
            "name": form.get("name"),
            "description": form.get("description"),
            "is_active": form.get("is_active", "true"),
        }
        try:
            svc.table("departments").insert(data).execute()
            flash("Department added successfully.", "success")
            return redirect(url_for("departments.departments_list"))
        except Exception as exc:
            flash(f"Failed to add department: {exc}", "error")
    return render_template("departments/add.html")


@departments_bp.route("/<dept_id>/edit", methods=["GET", "POST"])
def edit(dept_id):
    svc = _service()
    if request.method == "POST":
        form = request.form
        updates = {
            "name": form.get("name"),
            "description": form.get("description"),
            "is_active": form.get("is_active"),
            "updated_at": datetime.utcnow().isoformat(),
        }
        try:
            svc.table("departments").update(updates).eq("id", dept_id).execute()
            flash("Department updated.", "success")
            return redirect(url_for("departments.departments_list"))
        except Exception as exc:
            flash(f"Update failed: {exc}", "error")
    try:
        dept = svc.table("departments").select("*").eq("id", dept_id).single().execute().data
    except Exception as exc:
        flash(f"Department not found: {exc}", "error")
        return redirect(url_for("departments.departments_list"))
    return render_template("departments/edit.html", department=dept)


@departments_bp.route("/<dept_id>/toggle", methods=["POST"])
def toggle(dept_id):
    svc = _service()
    try:
        dept = svc.table("departments").select("is_active").eq("id", dept_id).single().execute().data
        new_status = not dept.get("is_active", True)
        svc.table("departments").update({"is_active": new_status, "updated_at": datetime.utcnow().isoformat()}).eq("id", dept_id).execute()
        return jsonify({"success": True, "is_active": new_status})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@departments_bp.route("/<dept_id>/delete", methods=["POST"])
def delete(dept_id):
    """Delete a department.

    Employees reference a department by NAME (a plain text column, not a
    foreign key), so deleting an in-use department would silently orphan its
    employees. The count below blocks that instead.
    """
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase is not configured."}), 500

    try:
        dept = svc.table("departments").select("id, name").eq("id", dept_id).single().execute().data
    except Exception:
        return jsonify({"success": False, "error": "Department not found."}), 404

    try:
        cnt = svc.table("employees").select("id", count="exact") \
            .eq("department", dept.get("name")).execute()
        assigned = cnt.count or 0
    except Exception as exc:
        # Cannot prove the department is unused - refuse rather than orphan staff.
        return jsonify({
            "success": False,
            "error": f"Could not check whether the department is in use: {exc}",
        }), 500

    if assigned:
        return jsonify({
            "success": False,
            "error": (f"'{dept.get('name')}' still has {assigned} employee(s) "
                      f"assigned. Reassign them before deleting the department."),
        }), 409

    try:
        svc.table("departments").delete().eq("id", dept_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    return jsonify({"success": True})


@departments_bp.route("/<dept_id>/employees")
def employees(dept_id):
    svc = _service()
    try:
        dept = svc.table("departments").select("*").eq("id", dept_id).single().execute().data
    except Exception as exc:
        flash(f"Department not found: {exc}", "error")
        return redirect(url_for("departments.departments_list"))
    try:
        emps = svc.table("employees").select("*").eq("department", dept.get("name")).order("full_name").execute().data or []
    except Exception:
        emps = []
    return render_template("departments/view.html", department=dept, employees=emps)
