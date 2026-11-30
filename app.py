"""
================================================================================
WORKZONE - Smart Workforce. Better Management.
================================================================================
Admin Website - Flask Application Entry Point

Run the admin website with:

    python app.py

Requirements:
    pip install -r requirements.txt
    Copy .env.example to .env and configure Supabase credentials.

Both the Admin Website and the Supervisor Flutter App share the same
Supabase PostgreSQL database.
================================================================================
"""

import os
import secrets
import sys
from datetime import datetime, timezone

from flask import Flask, render_template, redirect, url_for, request, session, jsonify, flash
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from config.settings import (
    SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY,
    APP_SECRET_KEY, APP_BASE_URL, COMPANY_TIMEZONE, COMPANY_CURRENCY,
    is_configured, require_service_role,
)

# Import Supabase client
from supabase import create_client, Client

# ---------------------------------------------------------------------------
# Session secret resolution
# ---------------------------------------------------------------------------
# Never fall back to a publicly-known development default: a leaked default
# secret lets anyone forge a signed session cookie.
_KNOWN_DEV_SECRETS = frozenset({
    "dev-secret-change-me",
    "workzone-dev-secret-change-in-production",
    "secret",
    "changeme",
})
_SECRET_KEY_MIN_LENGTH = 32
_SECRET_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "instance", ".secret_key"
)


def _resolve_secret_key():
    """Resolve the Flask session secret (identical for every worker/restart).

    Order:
      1. APP_SECRET_KEY from the environment - but only when it is a real
         secret (>= 32 chars and not a well-known development default).
      2. instance/.secret_key - generated once and persisted, so sessions
         survive restarts and stay valid across gunicorn workers.
      3. A freshly generated key written to instance/.secret_key; if the
         filesystem is read-only we fall back to a per-process key instead of
         crashing at boot.
    """
    configured = (APP_SECRET_KEY or "").strip()
    if (len(configured) >= _SECRET_KEY_MIN_LENGTH
            and configured not in _KNOWN_DEV_SECRETS):
        return configured

    try:
        if os.path.exists(_SECRET_FILE):
            with open(_SECRET_FILE, "r", encoding="utf-8") as fh:
                persisted = fh.read().strip()
            if len(persisted) >= _SECRET_KEY_MIN_LENGTH:
                return persisted
        generated = secrets.token_hex(32)
        os.makedirs(os.path.dirname(_SECRET_FILE), exist_ok=True)
        with open(_SECRET_FILE, "w", encoding="utf-8") as fh:
            fh.write(generated)
        return generated
    except OSError:
        # Read-only filesystem: keep serving (sessions just do not survive a
        # process restart) rather than failing to start.
        return secrets.token_hex(32)


# ---------------------------------------------------------------------------
# Default-deny auth gate endpoint sets
# ---------------------------------------------------------------------------
# Public: reachable without a session (sign-in flow, health, static assets).
PUBLIC_ENDPOINTS = frozenset({
    "static", "root", "health", "configure",
    "auth.login", "auth.logout", "auth.forgot_password", "auth.reset_password",
    # Guarded inside the route itself (local debug traffic only) - see auth.py.
    "auth.provision_demo",
})

# Self-authenticating endpoints: they answer with their own 401 JSON, so the
# gate must not turn them into a login redirect.
SELF_AUTH_ENDPOINTS = frozenset({
    "auth.profile",
    "auth.change_password",
})

# The only admin pages a signed-in supervisor (web role) may open. The
# notification centre is user-scoped in notifications.py.
SUPERVISOR_ENDPOINTS = frozenset({
    "notifications.notifications_list",
    "notifications.mark_read",
    "notifications.mark_all_read",
    "notifications.delete",
    "notifications.unread_count",
})

# ---------------------------------------------------------------------------
# Flask Application Factory
# ---------------------------------------------------------------------------

def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.secret_key = _resolve_secret_key()
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["SESSION_PERMANENT"] = True
    app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 8  # 8 hours
    # Cookie hardening: never readable from JavaScript, sent on same-site
    # requests only; Secure is opt-in so plain-HTTP local development works.
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = (
        os.getenv("WORKZONE_COOKIE_SECURE", "").strip() == "1"
    )
    app.config["SUPABASE_URL"] = SUPABASE_URL
    app.config["SUPABASE_ANON_KEY"] = SUPABASE_ANON_KEY
    app.config["SUPABASE_SERVICE_ROLE_KEY"] = require_service_role()
    app.config["SUPABASE_CONFIGURED"] = bool(SUPABASE_URL and SUPABASE_ANON_KEY)
    app.config["COMPANY_TIMEZONE"] = COMPANY_TIMEZONE
    app.config["COMPANY_CURRENCY"] = COMPANY_CURRENCY
    app.config["APP_BASE_URL"] = APP_BASE_URL

    # -----------------------------------------------------------------------
    # Supabase Clients
    #   anon_client  -> used with user JWT (RLS enforced)
    #   service_client -> backend only, bypasses RLS (NEVER exposed to client)
    # -----------------------------------------------------------------------
    if SUPABASE_URL and SUPABASE_ANON_KEY:
        anon_client: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
    else:
        anon_client = None

    if SUPABASE_URL and require_service_role():
        service_client: Client = create_client(SUPABASE_URL, require_service_role())
    else:
        service_client = None

    app.supabase_anon = anon_client
    app.supabase_service = service_client

    # Make clients available in templates via a context processor
    @app.context_processor
    def inject_globals():
        now = datetime.now()
        user = get_current_user()
        company_id = current_company_id()
        logo_url = None
        company_name = "WORKZONE"
        if app.supabase_service and company_id:
            try:
                s = app.supabase_service.table("company_settings").select("name, logo_path").eq("company_id", company_id).single().execute()
                if s.data:
                    company_name = s.data.get("name", company_name)
                    if s.data.get("logo_path"):
                        signed = app.supabase_service.storage.from_("company-assets").create_signed_url(s.data["logo_path"], 3600)
                        logo_url = signed.get("signedURL") or signed.get("signedUrl")
            except Exception:
                pass

        user_name = "Admin"
        user_avatar = None
        if user:
            user_name = user.get("email", "Admin").split("@")[0]
            ua = user.get("user_metadata", {}).get("avatar_url")
            if ua:
                user_avatar = ua

        return {
            "app_name": "WORKZONE",
            "app_tagline": "Smart Workforce. Better Management.",
            "company_name": company_name,
            "logo_url": logo_url,
            "company_timezone": COMPANY_TIMEZONE,
            "company_currency": COMPANY_CURRENCY,
            "current_year": now.year,
            "current_date": now.strftime("%Y-%m-%d"),
            "current_time": now.strftime("%H:%M:%S"),
            "user_name": user_name,
            "user_avatar": user_avatar,
        }

    # -----------------------------------------------------------------------
    # Authentication Helpers
    # -----------------------------------------------------------------------
    def get_current_user():
        """Return the authenticated Supabase user dict from session, or None."""
        user = session.get("user")
        if not user:
            return None
        # Refresh the anon client session with the stored access token
        access_token = user.get("access_token")
        if access_token:
            try:
                anon_client.auth.set_session(access_token, user.get("refresh_token"))
            except Exception:
                pass
        return user

    def require_auth():
        """Decorator: require sign-in."""
        from functools import wraps
        def decorator(f):
            @wraps(f)
            def wrapped(*args, **kwargs):
                if not get_current_user():
                    return redirect(url_for("auth.login", next=request.path))
                return f(*args, **kwargs)
            return wrapped
        return decorator

    def require_role(*allowed_roles):
        """Decorator: require sign-in and one of the allowed roles."""
        from functools import wraps
        def decorator(f):
            @wraps(f)
            def wrapped(*args, **kwargs):
                user = get_current_user()
                if not user:
                    return redirect(url_for("auth.login", next=request.path))
                user_role = (session.get("user_role") or "").lower()
                if user_role not in [r.lower() for r in allowed_roles]:
                    flash("You do not have permission to access this page.", "error")
                    return redirect(url_for("dashboard.index"))
                return f(*args, **kwargs)
            return wrapped
        return decorator

    def current_company_id():
        return session.get("company_id")

    def current_user_id():
        user = get_current_user()
        return user.get("id") if user else None

    # Expose helpers to templates
    app.jinja_env.globals["get_current_user"] = get_current_user
    app.jinja_env.globals["current_company_id"] = current_company_id
    app.jinja_env.globals["current_user_id"] = current_user_id

    # -----------------------------------------------------------------------
    # Error Handlers
    # -----------------------------------------------------------------------
    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template("errors/500.html"), 500

    # -----------------------------------------------------------------------
    # Register Blueprints
    # -----------------------------------------------------------------------
    from backend.routes.auth import auth_bp
    from backend.routes.dashboard import dashboard_bp
    from backend.routes.employees import employees_bp
    from backend.routes.departments import departments_bp
    from backend.routes.assignments import assignments_bp
    from backend.routes.attendance import attendance_bp
    from backend.routes.working_hours import working_hours_bp
    from backend.routes.salary import salary_bp
    from backend.routes.reports import reports_bp
    from backend.routes.supervisors import supervisors_bp
    from backend.routes.settings import settings_bp
    from backend.routes.work import work_bp
    from backend.routes.notifications import notifications_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(employees_bp)
    app.register_blueprint(departments_bp)
    app.register_blueprint(assignments_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(working_hours_bp)
    app.register_blueprint(salary_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(supervisors_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(work_bp)
    app.register_blueprint(notifications_bp)

    # -----------------------------------------------------------------------
    # Health / Root
    # -----------------------------------------------------------------------
    @app.route("/")
    def root():
        if get_current_user():
            return redirect(url_for("dashboard.index"))
        return redirect(url_for("auth.login"))

    @app.route("/health")
    def health():
        return jsonify({"status": "ok", "service": "workzone-admin", "configured": app.config.get("SUPABASE_CONFIGURED", False)})

    @app.route("/configure")
    def configure():
        """Configuration status page (shown when Supabase credentials are missing)."""
        return render_template("configure.html")

    # -----------------------------------------------------------------------
    # Default-deny auth gate
    #   - public / self-authenticating endpoints pass straight through
    #   - unauthenticated: XHR or JSON Accept -> 401 JSON, otherwise -> login
    #   - supervisor role: only the supervisor-safe endpoint set
    #   - admin role: full access to the admin modules
    # -----------------------------------------------------------------------
    @app.before_request
    def _enforce_auth_gate():
        endpoint = request.endpoint
        if (endpoint is None
                or endpoint in PUBLIC_ENDPOINTS
                or endpoint in SELF_AUTH_ENDPOINTS):
            return None

        if not session.get("user"):
            if _wants_json():
                return jsonify({"error": "authentication required"}), 401
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for("auth.login", next=next_url))

        role = (session.get("user_role") or "").lower()
        if role != "admin" and endpoint not in SUPERVISOR_ENDPOINTS:
            # Supervisors only get the (user-scoped) notification centre.
            return redirect(url_for("notifications.notifications_list"))
        return None

    def _wants_json():
        """True when the caller expects JSON rather than an HTML page."""
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return True
        return "application/json" in (request.headers.get("Accept") or "").lower()

    # -----------------------------------------------------------------------
    # Supabase configuration gate (setup mode)
    # -----------------------------------------------------------------------
    @app.before_request
    def _require_configured_for_supabase_routes():
        # The sign-in flow must work (and explain itself) even before Supabase
        # credentials are configured; everything else needs a configured backend.
        allowed = {
            "auth.login", "auth.logout", "auth.forgot_password",
            "auth.reset_password", "auth.change_password",
            "auth.provision_demo", "auth.profile",
            "static", "health", "configure", "root",
        }
        if request.endpoint in allowed:
            return None
        if not app.config.get("SUPABASE_CONFIGURED", False):
            return redirect(url_for("configure"))

    return app


# ---------------------------------------------------------------------------
# Application instance (for `python app.py` and WSGI servers like gunicorn)
# ---------------------------------------------------------------------------

app = create_app()

if __name__ == "__main__":
    # Validate configuration before starting
    if not is_configured():
        print("\n" + "=" * 60)
        print("WORKZONE - Configuration Warning")
        print("=" * 60)
        print("SUPABASE_URL and SUPABASE_ANON_KEY are not configured.")
        print("Copy .env.example to .env and fill in your Supabase credentials.")
        print("The service-role key is required for backend operations.")
        print("=" * 60 + "\n")

    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
