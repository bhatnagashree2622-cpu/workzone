"""
WORKZONE - Supervisor Management Routes
Add, edit, assign employees, activate/deactivate supervisors.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, session
from datetime import datetime
import uuid

supervisors_bp = Blueprint("supervisors", __name__, url_prefix="/supervisors")

MIN_PASSWORD_LENGTH = 8


def _service():
    return current_app.supabase_service


def _gen_supervisor_id():
    return "SUP" + uuid.uuid4().hex[:6].upper()


def _is_duplicate_email_error(exc):
    """Detect Supabase Auth 'email already registered' errors."""
    msg = str(exc).lower()
    return any(token in msg for token in ("already registered", "email_exists", "already been registered"))


def _delete_auth_user(svc, user_id):
    """Best-effort rollback of a Supabase Auth user."""
    try:
        svc.auth.admin.delete_user(user_id)
    except Exception:
        pass


def _audit(action, entity_id, details=None):
    """Write an admin audit-log entry (never raises)."""
    svc = _service()
    if svc is None:
        return
    user = session.get("user") or {}
    try:
        svc.table("audit_logs").insert({
            "user_id": user.get("id"),
            "user_type": "admin",
            "action": action,
            "entity_type": "supervisor",
            "entity_id": entity_id,
            "details": details or {},
        }).execute()
    except Exception:
        pass


@supervisors_bp.route("/")
def supervisors_list():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    try:
        query = svc.table("supervisors").select("*")
        if search:
            query = query.ilike("full_name", f"%{search}%")
        if status:
            query = query.eq("account_status", status)
        res = query.order("created_at", desc=True).execute()
        supervisors = res.data or []
    except Exception as exc:
        flash(f"Failed to load supervisors: {exc}", "error")
        supervisors = []

    try:
        employees = svc.table("employees").select("id, employee_id, full_name").order("full_name").execute().data or []
    except Exception:
        employees = []

    return render_template("supervisors/list.html", supervisors=supervisors, employees=employees, search=search, status=status)


@supervisors_bp.route("/add", methods=["GET", "POST"])
def add():
    """
    Add a supervisor AND create their Supervisor App login account.

    Order (with compensating rollback on failure):
      1. Supabase Auth user  (password hashed by Supabase, never stored by us)
      2. profiles row        (role='supervisor', id == auth user id)
      3. supervisors row     (linked via profile_id)
    Success is only reported after all three succeed.
    """
    svc = _service()
    form = request.form

    if request.method == "POST":
        full_name = (form.get("full_name") or "").strip()
        email = (form.get("email") or "").strip()
        mobile = (form.get("mobile") or "").strip()
        login_email = (form.get("login_email") or "").strip() or email
        password = form.get("password") or ""
        confirm_password = form.get("confirm_password") or ""

        # ---- Server-side validation (never trust the browser) ----
        errors = []
        if not full_name:
            errors.append("Full name is required.")
        if not email:
            errors.append("Email address is required.")
        if not mobile:
            errors.append("Mobile number is required.")
        if not login_email:
            errors.append("Login email is required.")
        if len(password) < MIN_PASSWORD_LENGTH:
            errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        if password != confirm_password:
            errors.append("Password and Confirm Password do not match.")
        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("supervisors/add.html", form=form)

        if svc is None:
            flash("Supabase service client is not configured. Set SUPABASE_SERVICE_ROLE_KEY in .env.", "error")
            return render_template("supervisors/add.html", form=form)

        # ---- Step 0: duplicate login email pre-check ----
        try:
            existing = svc.table("profiles").select("id").eq("email", login_email).limit(1).execute().data
            if existing:
                flash(f"An account with login email '{login_email}' already exists.", "error")
                return render_template("supervisors/add.html", form=form)
        except Exception:
            pass  # pre-check is best-effort; create_user will catch duplicates too

        account_status = form.get("account_status", "active")
        supervisor_data = {
            "supervisor_id": (form.get("supervisor_id") or "").strip() or _gen_supervisor_id(),
            "full_name": full_name,
            "email": email,
            "mobile": mobile,
            "designation": (form.get("designation") or "").strip(),
            "department": (form.get("department") or "").strip(),
            "assigned_locations": (form.get("assigned_locations") or "").strip(),
            "account_status": account_status,
        }

        # ---- Step 1: create the Supabase Auth user ----
        try:
            auth_resp = svc.auth.admin.create_user({
                "email": login_email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"role": "supervisor", "full_name": full_name},
            })
            auth_user_id = auth_resp.user.id if auth_resp and auth_resp.user else None
        except Exception as exc:
            if _is_duplicate_email_error(exc):
                flash(f"An account with login email '{login_email}' already exists.", "error")
            else:
                flash(f"Failed to create login account: {exc}", "error")
            return render_template("supervisors/add.html", form=form)

        if not auth_user_id:
            flash("Failed to create login account: no user id returned by Supabase Auth.", "error")
            return render_template("supervisors/add.html", form=form)

        # ---- Step 2: create the profiles row ----
        try:
            svc.table("profiles").insert({
                "id": auth_user_id,
                "email": login_email,
                "full_name": full_name,
                "role": "supervisor",
                "mobile": mobile,
                "company_id": session.get("company_id"),
                "is_active": account_status == "active",
            }).execute()
        except Exception as exc:
            _delete_auth_user(svc, auth_user_id)
            flash(f"Supervisor profile could not be saved, so the login account was rolled back. Error: {exc}", "error")
            return render_template("supervisors/add.html", form=form)

        # ---- Step 3: create the supervisors row, linked to the login ----
        supervisor_data["profile_id"] = auth_user_id
        try:
            # Use upsert so re-running is safe if the supervisor_id already exists.
            created = svc.table("supervisors").upsert(supervisor_data, on_conflict=["supervisor_id"]).execute()
            created_id = (created.data or [{}])[0].get("id") if created.data else None
        except Exception as exc:
            try:
                svc.table("profiles").delete().eq("id", auth_user_id).execute()
            except Exception:
                pass
            _delete_auth_user(svc, auth_user_id)
            flash(f"Supervisor record could not be saved, so the login account was rolled back. Error: {exc}", "error")
            return render_template("supervisors/add.html", form=form)

        _audit("supervisor_created", created_id, {
            "login_email": login_email,
            "supervisor_id": supervisor_data["supervisor_id"],
            "full_name": full_name,
        })
        flash(
            f"Supervisor added and login account created for {login_email}. "
            "They can now sign in to the Supervisor App with that email and password.",
            "success",
        )
        return redirect(url_for("supervisors.supervisors_list"))

    return render_template("supervisors/add.html", form=form)


@supervisors_bp.route("/<supvisor_id>/edit", methods=["GET", "POST"])
def edit(supvisor_id):
    svc = _service()
    if request.method == "POST":
        form = request.form
        updates = {
            "full_name": form.get("full_name"),
            "email": form.get("email"),
            "mobile": form.get("mobile"),
            "designation": form.get("designation"),
            "department": form.get("department"),
            "assigned_locations": form.get("assigned_locations"),
            "account_status": form.get("account_status"),
            "updated_at": datetime.utcnow().isoformat(),
        }
        try:
            svc.table("supervisors").update(updates).eq("id", supvisor_id).execute()
            flash("Supervisor updated.", "success")
            return redirect(url_for("supervisors.supervisors_list"))
        except Exception as exc:
            flash(f"Update failed: {exc}", "error")
    try:
        sup = svc.table("supervisors").select("*").eq("id", supvisor_id).single().execute().data
    except Exception as exc:
        flash(f"Supervisor not found: {exc}", "error")
        return redirect(url_for("supervisors.supervisors_list"))
    return render_template("supervisors/edit.html", supervisor=sup)


@supervisors_bp.route("/<supvisor_id>/toggle", methods=["POST"])
def toggle(supvisor_id):
    svc = _service()
    try:
        sup = svc.table("supervisors").select("account_status").eq("id", supvisor_id).single().execute().data
        new_status = "inactive" if sup.get("account_status") == "active" else "active"
        svc.table("supervisors").update({"account_status": new_status}).eq("id", supvisor_id).execute()
        return jsonify({"success": True, "status": new_status})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@supervisors_bp.route("/<supervisor_id>/delete", methods=["POST"])
def delete(supervisor_id):
    """Delete a supervisor, their linked login profile and auth account.

    Safe from the database side: every FK pointing at supervisors(id) is
    `on delete set null` (employees.assigned_supervisor, work/attendance
    supervisor_id, ...), so no other row is lost.
    """
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase is not configured."}), 500

    try:
        sup = svc.table("supervisors") \
            .select("id, full_name, supervisor_id, profile_id") \
            .eq("id", supervisor_id).single().execute().data
    except Exception:
        return jsonify({"success": False, "error": "Supervisor not found."}), 404

    try:
        svc.table("supervisors").delete().eq("id", supervisor_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    # Best-effort cleanup of the login this supervisor signs in with.
    profile_id = sup.get("profile_id")
    if profile_id:
        try:
            svc.table("profiles").delete().eq("id", profile_id).execute()
        except Exception:
            pass
        _delete_auth_user(svc, profile_id)

    _audit("supervisor_deleted", supervisor_id, {
        "full_name": sup.get("full_name"),
        "supervisor_id": sup.get("supervisor_id"),
    })
    return jsonify({"success": True})


@supervisors_bp.route("/<supervisor_id>/set-password", methods=["POST"])
def set_password(supervisor_id):
    """
    Admin action: reset a supervisor's Supervisor App password, or create the
    login account for supervisors added before login accounts existed.

    Accepts JSON (fetch) or a plain HTML form post.
    Passwords are pushed to Supabase Auth (hashed there) - never stored here.
    """
    svc = _service()
    payload = request.get_json(silent=True)
    if payload is None:
        payload = request.form.to_dict()

    password = (payload.get("password") or "").strip()
    if "confirm_password" in payload:
        confirm_password = (payload.get("confirm_password") or "").strip()
    else:
        confirm_password = password  # JSON clients may send only "password"
    login_email = (payload.get("login_email") or "").strip()

    def fail(message, code):
        if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "error": message}), code
        flash(message, "error")
        return redirect(url_for("supervisors.supervisors_list"))

    # ---- Validation (before any service call) ----
    if len(password) < MIN_PASSWORD_LENGTH:
        return fail(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.", 400)
    if password != confirm_password:
        return fail("Password and Confirm Password do not match.", 400)
    if svc is None:
        return fail("Supabase service client is not configured.", 503)

    # ---- Load the supervisor ----
    try:
        sup = svc.table("supervisors").select("id, full_name, email, profile_id, account_status").eq("id", supervisor_id).single().execute().data
    except Exception:
        return fail("Supervisor not found.", 404)

    profile_id = sup.get("profile_id")

    # ---- Case A: login exists -> reset the password ----
    if profile_id:
        try:
            svc.auth.admin.update_user_by_id(profile_id, {"password": password})
        except Exception as exc:
            return fail(f"Password reset failed: {exc}", 500)
        try:
            svc.table("profiles").update({"is_active": sup.get("account_status") == "active"}).eq("id", profile_id).execute()
        except Exception:
            pass
        _audit("supervisor_password_reset", sup.get("id"), {"login_profile_id": profile_id})
        message = "Password reset successfully. The supervisor can now sign in with the new password."
        if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": True, "mode": "reset", "message": message})
        flash(message, "success")
        return redirect(url_for("supervisors.supervisors_list"))

    # ---- Case B: no login yet -> create auth user + profile + link ----
    email = login_email or (sup.get("email") or "")
    if not email:
        return fail("This supervisor has no email on record - enter a login email first.", 400)

    try:
        auth_resp = svc.auth.admin.create_user({
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"role": "supervisor", "full_name": sup.get("full_name")},
        })
        auth_user_id = auth_resp.user.id if auth_resp and auth_resp.user else None
    except Exception as exc:
        if _is_duplicate_email_error(exc):
            return fail(f"An account with email '{email}' already exists. Use password reset instead.", 409)
        return fail(f"Account creation failed: {exc}", 500)
    if not auth_user_id:
        return fail("Account creation failed: no user id returned by Supabase Auth.", 500)

    try:
        svc.table("profiles").insert({
            "id": auth_user_id,
            "email": email,
            "full_name": sup.get("full_name"),
            "role": "supervisor",
            "mobile": None,
            "company_id": session.get("company_id"),
            "is_active": sup.get("account_status") == "active",
        }).execute()
    except Exception as exc:
        _delete_auth_user(svc, auth_user_id)
        return fail(f"Profile save failed and was rolled back: {exc}", 500)

    updates = {"profile_id": auth_user_id}
    if not sup.get("email"):
        updates["email"] = email
    try:
        svc.table("supervisors").update(updates).eq("id", supervisor_id).execute()
    except Exception as exc:
        try:
            svc.table("profiles").delete().eq("id", auth_user_id).execute()
        except Exception:
            pass
        _delete_auth_user(svc, auth_user_id)
        return fail(f"Linking the login to this supervisor failed and was rolled back: {exc}", 500)

    _audit("supervisor_login_created", sup.get("id"), {"login_email": email})
    message = f"Login account created for {email}. The supervisor can now sign in to the Supervisor App."
    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": True, "mode": "created", "login_email": email, "message": message})
    flash(message, "success")
    return redirect(url_for("supervisors.supervisors_list"))


@supervisors_bp.route("/<supvisor_id>/assign-employees", methods=["POST"])
def assign_employees(supvisor_id):
    svc = _service()
    employee_ids = request.form.getlist("employee_ids")
    if not employee_ids:
        return jsonify({"success": False, "error": "No employees selected"}), 400
    try:
        for eid in employee_ids:
            svc.table("employees").update({"assigned_supervisor": supvisor_id}).eq("id", eid).execute()
        return jsonify({"success": True, "assigned": len(employee_ids)})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@supervisors_bp.route("/activity")
def activity():
    svc = _service()
    try:
        res = svc.table("audit_logs").select("*").eq("user_type", "supervisor").order("created_at", desc=True).limit(50).execute()
        activity = res.data or []
    except Exception:
        activity = []
    return render_template("supervisors/activity.html", activity=activity)


@supervisors_bp.route("/<supvisor_id>/profile")
def profile(supvisor_id):
    """Supervisor profile page."""
    svc = _service()
    try:
        sup = svc.table("supervisors").select("*, profiles(email)").eq("id", supvisor_id).single().execute().data
    except Exception as exc:
        flash(f"Supervisor not found: {exc}", "error")
        return redirect(url_for("supervisors.supervisors_list"))

    # Assigned employees count
    try:
        emp_count = svc.table("employees").select("id", count="exact").eq("assigned_supervisor", supvisor_id).execute()
        sup["employee_count"] = emp_count.count or 0
    except Exception:
        sup["employee_count"] = 0

    # Assigned works count
    try:
        work_count = svc.table("work_assignments").select("id", count="exact").eq("supervisor_id", supvisor_id).execute()
        sup["work_count"] = work_count.count or 0
    except Exception:
        sup["work_count"] = 0

    # Recent activity
    try:
        res = svc.table("audit_logs").select("*").eq("user_id", sup.get("profile_id")).order("created_at", desc=True).limit(10).execute()
        recent_activity = res.data or []
    except Exception:
        recent_activity = []

    return render_template("supervisors/profile.html", supervisor=sup, recent_activity=recent_activity)
