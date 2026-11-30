"""
WORKZONE - Authentication helpers.
"""
from flask import session, redirect, url_for, request
from functools import wraps


def get_current_user():
    return session.get("user")


def require_auth():
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not get_current_user():
                return redirect(url_for("auth.login", next=request.path))
            return f(*args, **kwargs)
        return wrapped
    return decorator


def require_role(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if not user:
                return redirect(url_for("auth.login", next=request.path))
            user_role = (session.get("user_role") or "").lower()
            if user_role not in [r.lower() for r in allowed_roles]:
                from flask import flash
                flash("You do not have permission to access this page.", "error")
                return redirect(url_for("dashboard.index"))
            return f(*args, **kwargs)
        return wrapped
    return decorator
