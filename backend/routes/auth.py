"""
WORKZONE - Authentication Routes (Admin Website)

Handles admin/supervisor login against Supabase Auth.
Demo credentials (development only):
    Admin:    admin@123.com  / admin123
    Supervisor: super@123.com / super123

These accounts must be provisioned via supabase/seed.sql
or the /auth/provision-demo endpoint.
"""
import os
from flask import (
    Blueprint, render_template, redirect, url_for, request,
    session, flash, jsonify, current_app,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _clients():
    return current_app.supabase_anon, current_app.supabase_service


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Admin & Supervisor login page."""
    # Already signed in -> dashboard
    if session.get("user"):
        return redirect(url_for("dashboard.index"))

    anon_client, service_client = _clients()
    error = None
    next_url = request.args.get("next") or url_for("dashboard.index")
    # Only allow local redirects (prevents open-redirect via ?next=https://evil)
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = url_for("dashboard.index")

    # Supabase not configured
    if anon_client is None:
        flash("Supabase is not configured. Please set SUPABASE_URL and SUPABASE_ANON_KEY in .env.", "error")
        return render_template("login.html", error=error, next=next_url, config_missing=True)

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        role = (request.form.get("role") or "admin").strip().lower()

        if not email or not password:
            flash("Please enter both email and password.", "error")
            return render_template("login.html", error=error, next=next_url)

        try:
            # Sign in with Supabase Auth
            resp = anon_client.auth.sign_in_with_password({
                "email": email,
                "password": password,
            })
            user = resp.user
            if not user:
                flash("Invalid email or password.", "error")
                return render_template("login.html", error=error, next=next_url)

            # Determine role from profiles table (service role bypasses RLS)
            profile = None
            try:
                prof = service_client.table("profiles").select("*").eq("email", user.email).single().execute()
                profile = prof.data
            except Exception:
                profile = None

            user_role = "admin"
            company_id = None
            if profile:
                user_role = profile.get("role", "admin")
                company_id = profile.get("company_id")

            # Enforce role separation: admin login must be admin, supervisor login must be supervisor
            if role == "admin" and user_role != "admin":
                flash("This account is not authorised for the Admin website.", "error")
                # Sign out the mismatched user
                try:
                    anon_client.auth.sign_out()
                except Exception:
                    pass
                session.clear()
                return render_template("login.html", error=error, next=next_url)
            if role == "supervisor" and user_role != "supervisor":
                flash("This account is not authorised for the Admin website.", "error")
                try:
                    anon_client.auth.sign_out()
                except Exception:
                    pass
                session.clear()
                return render_template("login.html", error=error, next=next_url)

            # Populate session
            session.permanent = True
            session["user"] = {
                "id": user.id,
                "email": user.email,
                "access_token": resp.session.access_token,
                "refresh_token": resp.session.refresh_token,
            }
            session["user_role"] = user_role
            session["user_email"] = user.email
            session["company_id"] = company_id

            flash(f"Welcome back, {user.email}", "success")
            # Supervisors landing on the admin dashboard would be bounced by the
            # role gate - send them straight to their (user-scoped) notification centre.
            if user_role != "admin" and next_url == url_for("dashboard.index"):
                next_url = url_for("notifications.notifications_list")
            return redirect(next_url)

        except Exception as exc:
            msg = str(exc)
            if "Invalid login" in msg or "invalid" in msg.lower():
                flash("Invalid email or password.", "error")
            else:
                flash(f"Login failed: {msg}", "error")
            return render_template("login.html", error=error, next=next_url)

    return render_template("login.html", error=error, next=next_url)


@auth_bp.route("/logout")
def logout():
    anon_client, _ = _clients()
    try:
        anon_client.auth.sign_out()
    except Exception:
        pass
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile")
def profile():
    """Current user profile (JSON)."""
    user = session.get("user")
    if not user:
        return jsonify({"error": "not authenticated"}), 401
    return jsonify({
        "id": user.get("id"),
        "email": user.get("email"),
        "role": session.get("user_role"),
        "company_id": session.get("company_id"),
    })


@auth_bp.route("/profile-page")
def profile_page():
    """Admin profile page (HTML)."""
    user = session.get("user")
    if not user:
        return redirect(url_for("auth.login", next=request.path))
    svc = current_app.supabase_service
    user_id = user.get("id")
    profile_data = {}
    avatar_url = None
    if svc and user_id:
        try:
            prof = svc.table("profiles").select("*").eq("id", user_id).single().execute()
            profile_data = prof.data or {}
        except Exception:
            profile_data = {}
        try:
            if profile_data.get("avatar_url"):
                signed = svc.storage.from_("company-assets").create_signed_url(profile_data["avatar_url"], 3600)
                avatar_url = signed.get("signedURL") or signed.get("signedUrl")
        except Exception:
            avatar_url = None
    return render_template("auth/profile.html", profile=profile_data, avatar_url=avatar_url, user_email=user.get("email"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Forgot password - send reset link via Supabase."""
    anon_client, _ = _clients()
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        if not email:
            flash("Please enter your email address.", "error")
            return render_template("auth/forgot_password.html")
        if anon_client is None:
            flash("Supabase is not configured.", "error")
            return render_template("auth/forgot_password.html")
        try:
            anon_client.auth.reset_password_email(email)
            flash("If an account exists for this email, a password reset link has been sent.", "success")
            return redirect(url_for("auth.login"))
        except Exception as exc:
            flash(f"Failed to send reset link: {exc}", "error")
    return render_template("auth/forgot_password.html")


@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    """Reset password - Supabase flow."""
    anon_client, _ = _clients()
    if request.method == "POST":
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        access_token = request.form.get("access_token") or request.args.get("access_token")
        if not password or not confirm:
            flash("Please enter both password fields.", "error")
            return render_template("auth/reset_password.html", access_token=access_token)
        if password != confirm:
            flash("Passwords do not match.", "error")
            return render_template("auth/reset_password.html", access_token=access_token)
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template("auth/reset_password.html", access_token=access_token)
        if anon_client is None:
            flash("Supabase is not configured.", "error")
            return render_template("auth/reset_password.html", access_token=access_token)
        try:
            if access_token:
                anon_client.auth.update_user({"password": password}, access_token)
            else:
                anon_client.auth.update_user({"password": password})
            flash("Password reset successfully. Please sign in.", "success")
            return redirect(url_for("auth.login"))
        except Exception as exc:
            flash(f"Failed to reset password: {exc}", "error")
    return render_template("auth/reset_password.html", access_token=request.args.get("access_token", ""))


@auth_bp.route("/change-password", methods=["POST"])
def change_password():
    """Change password for logged-in user (AJAX)."""
    user = session.get("user")
    if not user:
        return jsonify({"success": False, "error": "Not authenticated"}), 401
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


@auth_bp.route("/provision-demo", methods=["POST"])
def provision_demo():
    """
    Provision the two demo accounts (development only).
    Creates companies, profiles and Supabase Auth users via the service role.
    Protected: only callable from localhost while running the debug server.
    """
    # NOTE: the previous guard was inverted (it blocked the dev default key and
    # allowed production). Only allow local development traffic now.
    if not current_app.debug or request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "disabled outside local development"}), 403

    _, service_client = _clients()

    if service_client is None:
        return jsonify({"error": "SUPABASE_SERVICE_ROLE_KEY is not configured"}), 500

    results = {}

    # 1. Ensure default company exists - idempotently.
    #    The previous version always INSERTed, which created a second row with
    #    the same name; the following .single() lookup then raised ("expected
    #    1 row, got 2"), company_id stayed None, and no profile row was ever
    #    written for a newly created user.
    company_name = "WORKZONE Solutions Pvt. Ltd."
    company_id = None
    try:
        existing = (
            service_client.table("companies")
            .select("id").eq("name", company_name).limit(1).execute().data
        )
        if existing:
            company_id = existing[0]["id"]
            results["company"] = {"reused": company_id}
        else:
            company = service_client.table("companies").insert({
                "name": company_name,
                "tagline": "Smart Workforce. Better Management.",
                "currency": "INR",
                "timezone": "Asia/Kolkata",
                "address": "Corporate Office, Workzone Campus",
                "city": "Hyderabad",
                "state": "Telangana",
                "pin_code": "500032",
                "country": "India",
                "is_active": True,
            }).execute()
            results["company"] = company.data
            if company.data:
                company_id = company.data[0]["id"]
    except Exception as exc:
        results["company_error"] = str(exc)

    # Fallback lookup (tolerates historical duplicates by taking the first row)
    if company_id is None:
        try:
            rows = (
                service_client.table("companies")
                .select("id").eq("name", company_name).limit(1).execute().data
            )
            company_id = rows[0]["id"] if rows else None
        except Exception:
            company_id = None

    # 2. Create Supabase Auth users + profiles
    demo_accounts = [
        {
            "email": "admin@123.com",
            "password": "admin123",
            "role": "admin",
            "full_name": "System Administrator",
            "mobile": "+91 90000 00001",
        },
        {
            "email": "super@123.com",
            "password": "super123",
            "role": "supervisor",
            "full_name": "Field Supervisor",
            "mobile": "+91 90000 00002",
        },
    ]

    for acct in demo_accounts:
        try:
            # Create auth user (service role can create with email confirmation skipped)
            auth_resp = service_client.auth.admin.create_user({
                "email": acct["email"],
                "password": acct["password"],
                "email_confirm": True,
                "user_metadata": {"role": acct["role"], "full_name": acct["full_name"]},
            })
            auth_user = auth_resp.user
            results[acct["email"]] = {"auth_user_id": auth_user.id if auth_user else None}

            # Create profile
            if auth_user and company_id:
                # Check if profile already exists (idempotent re-run).
                # NOTE: .limit(1) instead of .single() - .single() RAISES when
                # zero rows match, which is the normal case for a brand new
                # user. That exception was caught below and recorded as an
                # error, so the insert below never ran.
                existing = (
                    service_client.table("profiles")
                    .select("id").eq("id", auth_user.id).limit(1).execute().data
                )
                if not existing:
                    service_client.table("profiles").insert({
                        "id": auth_user.id,
                        "email": acct["email"],
                        "full_name": acct["full_name"],
                        "role": acct["role"],
                        "mobile": acct["mobile"],
                        "company_id": company_id,
                        "is_active": True,
                    }).execute()
        except Exception as exc:
            results[acct["email"] + "_error"] = str(exc)

    return jsonify({"message": "Demo provisioning attempted", "results": results})
