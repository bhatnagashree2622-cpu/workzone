"""
WORKZONE - Company Settings Routes
Company profile, branding, currency, timezone.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from datetime import datetime

from backend.utils.uploads import IMAGE_EXTENSIONS, MAX_IMAGE_BYTES, \
    validate_and_read, safe_display_name

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


def _service():
    return current_app.supabase_service


@settings_bp.route("/company", methods=["GET", "POST"])
def company():
    svc = _service()
    if request.method == "POST":
        form = request.form
        updates = {
            "name": form.get("company_name"),
            "tagline": form.get("tagline"),
            "currency": form.get("currency"),
            "timezone": form.get("timezone"),
            "address": form.get("address"),
            "city": form.get("city"),
            "state": form.get("state"),
            "pin_code": form.get("pin_code"),
            "country": form.get("country"),
            "phone": form.get("phone"),
            "email": form.get("email"),
            "website": form.get("website"),
            "updated_at": datetime.utcnow().isoformat(),
        }
        # Handle logo upload (image only, size-limited, forced Content-Type)
        file = request.files.get("logo")
        if file and file.filename:
            ext, content_type, file_bytes, error = validate_and_read(
                file, extensions=IMAGE_EXTENSIONS, max_bytes=MAX_IMAGE_BYTES)
            if error:
                flash(f"Logo upload rejected: {error}", "error")
            else:
                path = f"company-assets/logo_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{safe_display_name(file.filename, 40)}.{ext}"
                try:
                    if svc is None:
                        flash("Supabase service client is not configured.", "error")
                    else:
                        svc.storage.from_("company-assets").upload(path, file_bytes, {"content-type": content_type})
                        updates["logo_path"] = path
                except Exception as exc:
                    flash(f"Logo upload failed: {exc}", "error")

        try:
            # Upsert single settings row
            svc.table("company_settings").upsert(updates).execute()
            flash("Company settings saved.", "success")
        except Exception as exc:
            flash(f"Failed to save settings: {exc}", "error")
        return redirect(url_for("settings.company"))

    try:
        res = svc.table("company_settings").select("*").limit(1).execute()
        settings = res.data[0] if res.data else {}
    except Exception:
        settings = {}

    logo_url = None
    if settings.get("logo_path"):
        try:
            signed = svc.storage.from_("company-assets").create_signed_url(settings["logo_path"], 3600)
            logo_url = signed.get("signedURL") or signed.get("signedUrl")
        except Exception:
            logo_url = None

    return render_template("settings/company.html", settings=settings, logo_url=logo_url)


@settings_bp.route("/change-password", methods=["POST"])
def change_password():
    """Change password for logged-in admin (AJAX)."""
    user = session.get("user")
    if not user:
        return jsonify({"success": False, "error": "Not authenticated"}), 401
    if session.get("user_role", "").lower() != "admin":
        return jsonify({"success": False, "error": "Admin only"}), 403
    anon_client, _ = _clients()
    if anon_client is None:
        return jsonify({"success": False, "error": "Supabase not configured"}), 500
    data = request.get_json(silent=True) or {}
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    if not current_password or not new_password:
        return jsonify({"success": False, "error": "Both fields are required"}), 400
    if len(new_password) < 6:
        return jsonify({"success": False, "error": "Password must be at least 6 characters"}), 400
    try:
        access_token = user.get("access_token")
        refresh_token = user.get("refresh_token")
        # Verify current password by attempting sign-in
        try:
            anon_client.auth.sign_in_with_password({
                "email": user.get("email"),
                "password": current_password,
            })
        except Exception:
            return jsonify({"success": False, "error": "Current password is incorrect"}), 400
        # Update password
        anon_client.auth.update_user({"password": new_password}, access_token)
        # Refresh session tokens
        try:
            resp = anon_client.auth.refresh_session(refresh_token)
            session["user"]["access_token"] = resp.session.access_token
            session["user"]["refresh_token"] = resp.session.refresh_token
        except Exception:
            pass
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@settings_bp.route("/audit-logs")
def audit_logs():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    user_type = (request.args.get("user_type") or "").strip()
    action = (request.args.get("action") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 15))

    try:
        query = svc.table("audit_logs").select("*, profiles(email, full_name, role)")
        if search:
            query = query.ilike("action", f"%{search}%")
        if user_type:
            query = query.eq("user_type", user_type)
        if action:
            query = query.eq("action", action)

        count_res = svc.table("audit_logs").select("id", count="exact").execute()
        total = count_res.count or 0
        start = (page - 1) * per_page
        res = query.order("created_at", desc=True).range(start, start + per_page - 1).execute()
        logs = res.data or []
    except Exception as exc:
        flash(f"Failed to load audit logs: {exc}", "error")
        logs = []
        total = 0

    total_pages = max((total + per_page - 1) // per_page, 1)
    return render_template("settings/audit_logs.html", logs=logs,
                           search=search, user_type=user_type, action=action,
                           page=page, per_page=per_page, total=total, total_pages=total_pages)


@settings_bp.route("/general")
def general():
    svc = _service()
    try:
        res = svc.table("company_settings").select("*").limit(1).execute()
        settings = res.data[0] if res.data else {}
    except Exception:
        settings = {}
    return render_template("settings/general.html", settings=settings)


@settings_bp.route("/attendance-settings")
def attendance_settings():
    return render_template("settings/attendance.html")


@settings_bp.route("/salary-settings")
def salary_settings():
    return render_template("settings/salary.html")


@settings_bp.route("/users")
def users():
    return render_template("settings/user_management.html")
