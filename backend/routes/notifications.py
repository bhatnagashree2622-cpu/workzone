"""
WORKZONE - Notification Management Routes
Notification centre and history.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, session
from datetime import datetime

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


def _service():
    return current_app.supabase_service


@notifications_bp.route("/")
def notifications_list():
    svc = _service()
    user_id = session_user_id()
    user_type = session.get("user_role", "admin")
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 15))

    try:
        query = svc.table("notifications").select("*")
        if user_id:
            query = query.eq("user_id", user_id)
        if search:
            query = query.ilike("title", f"%{search}%")
        if status == "unread":
            query = query.eq("is_read", False)
        elif status == "read":
            query = query.eq("is_read", True)

        # Count must apply the same filters as the page itself
        count_query = svc.table("notifications").select("id", count="exact")
        if user_id:
            count_query = count_query.eq("user_id", user_id)
        if search:
            count_query = count_query.ilike("title", f"%{search}%")
        if status == "unread":
            count_query = count_query.eq("is_read", False)
        elif status == "read":
            count_query = count_query.eq("is_read", True)
        count_res = count_query.execute()
        total = count_res.count or 0
        start = (page - 1) * per_page
        res = query.order("created_at", desc=True).range(start, start + per_page - 1).execute()
        notifications = res.data or []
    except Exception as exc:
        flash(f"Failed to load notifications: {exc}", "error")
        notifications = []
        total = 0

    total_pages = max((total + per_page - 1) // per_page, 1)
    return render_template("notifications/list.html", notifications=notifications,
                           search=search, status=status,
                           page=page, per_page=per_page, total=total, total_pages=total_pages)


@notifications_bp.route("/<notif_id>/read", methods=["POST"])
def mark_read(notif_id):
    svc = _service()
    user_id = session_user_id()
    try:
        query = svc.table("notifications").update({"is_read": True}).eq("id", notif_id)
        if session.get("user_role", "admin") != "admin":
            query = query.eq("user_id", user_id)  # supervisors: own notifications only
        query.execute()
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@notifications_bp.route("/mark-all-read", methods=["POST"])
def mark_all_read():
    svc = _service()
    user_id = session_user_id()
    if not user_id:
        return jsonify({"success": False, "error": "Not authenticated"}), 401
    try:
        svc.table("notifications").update({"is_read": True}).eq("user_id", user_id).eq("is_read", False).execute()
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@notifications_bp.route("/<notif_id>/delete", methods=["POST"])
def delete(notif_id):
    svc = _service()
    user_id = session_user_id()
    try:
        query = svc.table("notifications").delete().eq("id", notif_id)
        if session.get("user_role", "admin") != "admin":
            query = query.eq("user_id", user_id)  # supervisors: own notifications only
        query.execute()
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@notifications_bp.route("/unread-count")
def unread_count():
    svc = _service()
    user_id = session_user_id()
    if not user_id:
        return jsonify({"count": 0})
    try:
        res = svc.table("notifications").select("id", count="exact").eq("user_id", user_id).eq("is_read", False).execute()
        return jsonify({"count": res.count or 0})
    except Exception:
        return jsonify({"count": 0})


def session_user_id():
    from flask import session
    u = session.get("user")
    return u.get("id") if u else None
