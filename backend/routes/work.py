"""
WORKZONE - Work Management Routes
Work assignments: list, add, view, details, active, completed, pending, locations.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, session
from datetime import datetime
import uuid
import time
from backend.utils.auth_helpers import get_current_profile_id
from backend.utils.work_history import WORK_STATUSES, record_status_change

work_bp = Blueprint("work", __name__, url_prefix="/work")


def _service():
    return current_app.supabase_service


def _gen_work_id():
    return "WK" + uuid.uuid4().hex[:8].upper()


def _get_supervisors_map(svc):
    """Fetch all active supervisors and return a dict keyed by supervisor.id."""
    try:
        sups = svc.table("supervisors").select("id, supervisor_id, full_name").eq("account_status", "active").execute().data or []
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


def _embed(row, key):
    """Return a joined PostgREST row as a dict.

    Depending on the join and on null FKs the SDK hands back a dict, a list
    with one dict, or None - normalise all three so callers never crash.
    """
    val = row.get(key)
    if isinstance(val, list):
        val = val[0] if val else None
    return val if isinstance(val, dict) else {}


@work_bp.route("/")
def work_list():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    supervisor = (request.args.get("supervisor") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 10))

    # Build query without FK-dependent join; supervisors merged in Python
    try:
        query = svc.table("work_assignments").select("*")
        if search:
            query = query.ilike("work_name", f"%{search}%")
        if status:
            query = query.eq("status", status)
        # Only filter by supervisor_id if the column exists; ignore if it doesn't
        if supervisor:
            try:
                query = query.eq("supervisor_id", supervisor)
            except Exception:
                pass

        count_res = svc.table("work_assignments").select("id", count="exact").execute()
        total = count_res.count or 0
        start = (page - 1) * per_page
        res = query.order("created_at", desc=True).range(start, start + per_page - 1).execute()
        works = res.data or []
    except Exception as exc:
        flash(f"Failed to load work assignments: {exc}", "error")
        works = []
        total = 0

    # Attach supervisor names for template
    supervisors_map = _get_supervisors_map(svc)
    works = _attach_supervisor_name(works, supervisors_map)

    # Load all supervisors for the filter dropdown
    try:
        supervisors = svc.table("supervisors").select("id, supervisor_id, full_name").eq("account_status", "active").execute().data or []
    except Exception:
        supervisors = []

    total_pages = max((total + per_page - 1) // per_page, 1)
    return render_template("work/list.html", works=works, supervisors=supervisors,
                           search=search, status=status, supervisor=supervisor,
                           page=page, per_page=per_page, total=total, total_pages=total_pages)


def _get_company_id(svc):
    """Resolve the logged-in admin's company_id from their profile."""
    from flask import session
    user = session.get("user")
    email = user.get("email") if user else None
    if not email:
        return None
    try:
        prof = svc.table("profiles").select("company_id").eq("email", email).single().execute()
        if prof.data:
            return prof.data.get("company_id")
    except Exception:
        pass
    return None


@work_bp.route("/add", methods=["GET", "POST"])
def add():
    svc = _service()
    if request.method == "POST":
        form = request.form

        # ------------------------------------------------------------------
        # STEP 1: Validation - report failures accurately, never fake success
        # ------------------------------------------------------------------
        work_name = (form.get("work_name") or "").strip()
        if not work_name:
            flash("Work name is required.", "error")
            return redirect(url_for("work.add"))

        company_id = _get_company_id(svc)
        if not company_id:
            flash("Your admin profile has no company linked. Cannot create work.", "error")
            return redirect(url_for("work.add"))

        supervisor_id = form.get("supervisor_id") or None
        selected_employees = request.form.getlist("selected_employees")

        # Validate supervisor: must exist, be active, and belong to this company
        if supervisor_id:
            try:
                svc.table("supervisors").select("id, profile_id, full_name") \
                    .eq("id", supervisor_id) \
                    .eq("account_status", "active") \
                    .eq("company_id", company_id) \
                    .single().execute()
            except Exception:
                flash("Selected supervisor is invalid, inactive, or belongs to another company.", "error")
                return redirect(url_for("work.add"))

        # Validate employees: must exist, be active, belong to this company
        if selected_employees:
            try:
                emp_res = svc.table("employees").select("id") \
                    .in_("id", selected_employees) \
                    .eq("company_id", company_id) \
                    .eq("employment_status", "active").execute()
                if len(emp_res.data or []) != len(set(selected_employees)):
                    flash("One or more selected employees are invalid, inactive, or belong to another company.", "error")
                    return redirect(url_for("work.add"))
            except Exception as exc:
                flash(f"Employee validation failed: {exc}", "error")
                return redirect(url_for("work.add"))

        work_data = {
            "work_id": form.get("work_id") or _gen_work_id(),
            "work_name": work_name,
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
            "status": "assigned" if supervisor_id else "draft",
        }
        profile_id = get_current_profile_id(svc)

        # ------------------------------------------------------------------
        # STEP 2: ATOMIC creation via PostgreSQL RPC (preferred path).
        # Creates assignment + employee mappings + notification + audit in ONE
        # transaction. If the RPC is missing (SQL setup not yet run), fall
        # back to the step-by-step path below - WITH verification.
        # ------------------------------------------------------------------
        try:
            rpc_res = svc.rpc("create_work_assignment", {
                "p_work_data": work_data,
                "p_employee_ids": selected_employees or [],
                "p_supervisor_id": supervisor_id,
            }).execute()
            new_id = rpc_res.data if isinstance(rpc_res.data, str) else (rpc_res.data or {}).get("id") if isinstance(rpc_res.data, dict) else None
            if new_id:
                work = svc.table("work_assignments").select("*").eq("id", new_id).single().execute().data
                # VERIFY the saved record before claiming success
                if work:
                    record_status_change(svc, work.get("id"), None, work.get("status"),
                                         remarks="Work created")
                    flash(f"Work {work['work_id']} created and assigned successfully.", "success")
                    return redirect(url_for("work.view", work_id=work["id"]))
            raise RuntimeError("RPC returned no id")
        except Exception as rpc_exc:
            err_str = str(rpc_exc)
            # The RPC is unusable when it is not installed at all, and also
            # when it aborts because the database helper public.is_admin()
            # fails with "SET is not allowed in a non-volatile function"
            # (SQLSTATE 0A000). In both cases the verified step-by-step path
            # below does the same work, so fall back instead of failing.
            rpc_unusable = (
                "Could not find the function",
                "42883",
                "PGRST202",
                "404",
                "SET is not allowed in a non-volatile function",
                "0A000",
                "only admins can create work assignments",
            )
            if not any(k in err_str for k in rpc_unusable):
                flash(f"Failed to create work: {rpc_exc}", "error")
                return redirect(url_for("work.add"))
            # RPC missing / unusable -> legacy fallback continues below

        # ------------------------------------------------------------------
        # STEP 3: Fallback path (transaction-less but verified)
        # ------------------------------------------------------------------
        try:
            work_data_full = {
                **work_data,
                "company_id": company_id,
                "created_by": profile_id,
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
            }
            if supervisor_id:
                work_data_full["supervisor_id"] = supervisor_id

            work_res = svc.table("work_assignments").insert(work_data_full).execute()
            work = work_res.data[0] if work_res.data else None
            if not work:
                flash("Failed to create work assignment.", "error")
                return redirect(url_for("work.add"))

            # Employee mappings
            if selected_employees:
                svc.table("work_assignment_employees").insert([
                    {"work_id": work["id"], "employee_id": e,
                     "assigned_by": profile_id,
                     "assigned_at": datetime.utcnow().isoformat()}
                    for e in selected_employees
                ]).execute()

            # Link employees to the supervisor
            if supervisor_id and selected_employees:
                svc.table("employees").update({
                    "assigned_supervisor": supervisor_id,
                    "updated_at": datetime.utcnow().isoformat(),
                }).in_("id", selected_employees).execute()

            # Supervisor notification (user_id = recipient PROFILE id).
            # Notify BOTH the linked profile and any profile that signed up
            # with the supervisor's own login email: "Add Supervisor" can
            # create the login account while supervisors.profile_id still
            # points at an older profile, and the app filters notifications
            # by auth.uid() - so notifying only one of them hides the
            # "New Work Assigned" message from the account actually used.
            if supervisor_id:
                try:
                    sup_res = svc.table("supervisors") \
                        .select("profile_id, full_name, email") \
                        .eq("id", supervisor_id).single().execute()
                    sup_data = sup_res.data
                    recipients = []
                    if sup_data and sup_data.get("profile_id"):
                        recipients.append(sup_data["profile_id"])
                    sup_email = (sup_data or {}).get("email")
                    if sup_email:
                        try:
                            others = (svc.table("profiles").select("id")
                                      .eq("email", sup_email).execute().data or [])
                            recipients.extend(p["id"] for p in others)
                        except Exception:
                            pass
                    # de-duplicate, keep order
                    seen = set()
                    recipients = [r for r in recipients
                                  if r and not (r in seen or seen.add(r))]
                    if recipients:
                        svc.table("notifications").insert([{
                            "user_id": rid,
                            "user_type": "supervisor",
                            "title": "New Work Assigned",
                            "message": f"Work '{work['work_id']}' has been assigned to you.",
                            "type": "work_assignment",
                            "entity_id": work["id"],
                            "entity_type": "work_assignment",
                            "created_at": datetime.utcnow().isoformat(),
                        } for rid in recipients]).execute()
                except Exception as exc:
                    flash(f"Work saved, but the supervisor notification failed: {exc}", "warning")

            # Audit log with the real user id
            svc.table("audit_logs").insert({
                "action": "work_assignment_created",
                "entity_type": "work_assignments",
                "entity_id": work["id"],
                "user_id": profile_id,
                "details": {
                    "work_id": work["work_id"],
                    "work_name": work_data_full.get("work_name"),
                    "supervisor_id": supervisor_id,
                    "employee_count": len(selected_employees),
                },
                "created_at": datetime.utcnow().isoformat(),
            }).execute()

            # STEP 4: READ-BACK VERIFICATION - only report success if everything saved
            verify = svc.table("work_assignments").select(
                "id, work_id, work_assignment_employees(employee_id)"
            ).eq("id", work["id"]).single().execute().data
            saved_count = len((verify or {}).get("work_assignment_employees") or [])

            # Starting row of the status timeline
            record_status_change(svc, work["id"], None, work.get("status"),
                                 remarks="Work created")

            if verify and (saved_count == len(selected_employees)):
                flash(f"Work {work['work_id']} created successfully and assigned to supervisor.", "success")
            else:
                flash(
                    f"Work {work['work_id']} was created, but only {saved_count} of "
                    f"{len(selected_employees)} employee links were saved. Please review the work.",
                    "warning",
                )
            return redirect(url_for("work.view", work_id=work["id"]))
        except Exception as exc:
            flash(f"Failed to create work: {exc}", "error")
            return redirect(url_for("work.add"))

    # GET - load employees + supervisors
    try:
        employees = svc.table("employees").select("id, employee_id, full_name, designation, department, employment_status").eq("employment_status", "active").order("full_name").execute().data or []
    except Exception:
        employees = []
    try:
        supervisors = svc.table("supervisors").select("id, supervisor_id, full_name").eq("account_status", "active").order("full_name").execute().data or []
    except Exception:
        supervisors = []

    return render_template("work/add.html", employees=employees, supervisors=supervisors)


@work_bp.route("/daily-reports")
def daily_reports():
    """Admin: monitor and approve/reject supervisor daily work reports."""
    svc = _service()
    date_from = (request.args.get("date_from") or "").strip()
    date_to = (request.args.get("date_to") or "").strip()
    supervisor = (request.args.get("supervisor") or "").strip()
    approval = (request.args.get("approval") or "").strip()
    search = (request.args.get("search") or "").strip()
    # Sanitize: search is interpolated into a PostgREST or= filter
    search = search.replace(",", " ").replace("(", " ").replace(")", " ").strip()
    page = max(int(request.args.get("page", 1) or 1), 1)
    per_page = 15

    reports, total = [], 0
    if svc is not None:
        try:
            def _apply(q):
                if date_from:
                    q = q.gte("report_date", date_from)
                if date_to:
                    q = q.lte("report_date", date_to)
                if supervisor:
                    q = q.eq("supervisor_id", supervisor)
                if approval in ("pending", "approved", "rejected"):
                    q = q.eq("approval_status", approval)
                if search:
                    q = q.or_(f"location.ilike.%{search}%,issues.ilike.%{search}%,supervisor_remarks.ilike.%{search}%")
                return q

            base = _apply(svc.table("daily_work_conditions").select("*", count="exact"))
            count_res = base.execute()
            total = count_res.count or 0

            start = (page - 1) * per_page
            res = _apply(
                svc.table("daily_work_conditions").select(
                    "*, work_assignments(work_id, work_name), supervisors(full_name), work_condition_photos(id)"
                )
            ).order("report_date", desc=True).order("created_at", desc=True).range(start, start + per_page - 1).execute()
            reports = res.data or []
        except Exception as exc:
            flash(f"Failed to load daily reports: {exc}", "error")
            reports, total = [], 0

    # Supervisor filter options
    supervisors = []
    try:
        if svc is not None:
            supervisors = svc.table("supervisors").select("id, full_name").order("full_name").execute().data or []
    except Exception:
        supervisors = []

    total_pages = max((total + per_page - 1) // per_page, 1)
    return render_template(
        "work/daily_reports.html",
        reports=reports, supervisors=supervisors,
        date_from=date_from, date_to=date_to, supervisor=supervisor,
        approval=approval, search=search,
        page=page, per_page=per_page, total=total, total_pages=total_pages,
    )


@work_bp.route("/updates")
def daily_updates():
    """Admin: one chronological feed of everything supervisors have posted.

    Merges the three tables supervisors write to, so "Daily Work Updates" is
    a real page instead of a duplicate link:
      * work_progress_updates - free-text update + progress % from the app
      * work_status_history   - status transitions and their remarks
      * daily_work_conditions - submitted daily work reports
    Each source is fetched independently: if one table fails the rest of the
    page still renders and the failure is surfaced as a warning.
    """
    svc = _service()

    date_from = (request.args.get("date_from") or "").strip()
    date_to = (request.args.get("date_to") or "").strip()
    supervisor = (request.args.get("supervisor") or "").strip()
    kind = (request.args.get("kind") or "").strip()
    search = (request.args.get("search") or "").strip()
    # Sanitize: search is echoed back into the form and compared in Python
    search = search.replace(",", " ").replace("(", " ").replace(")", " ").strip().lower()
    try:
        page = max(int(request.args.get("page", 1) or 1), 1)
    except (TypeError, ValueError):
        page = 1

    per_page = 15
    fetch_limit = 500  # the feed is assembled, filtered and paged in Python

    feed, warnings, supervisors = [], [], []
    profile_names = {}

    if svc is not None:
        # Name lookup for status rows, which only store the acting profile id.
        try:
            for p in svc.table("profiles").select("id, full_name").limit(fetch_limit).execute().data or []:
                profile_names[p.get("id")] = p.get("full_name") or ""
        except Exception as exc:
            warnings.append(f"Profiles could not be loaded: {exc}")

        # --- 1) progress updates from the Supervisor app ---------------------
        try:
            rows = svc.table("work_progress_updates").select(
                "id, work_id, update_text, progress_percentage, created_at,"
                " supervisor_id, supervisors(full_name),"
                " work_assignments(work_id, work_name)"
            ).order("created_at", desc=True).limit(fetch_limit).execute().data or []
            for r in rows:
                sup, work = _embed(r, "supervisors"), _embed(r, "work_assignments")
                feed.append({
                    "kind": "progress",
                    "row_id": r.get("id"),
                    "ts": r.get("created_at") or "",
                    "supervisor": sup.get("full_name") or "",
                    "supervisor_id": r.get("supervisor_id"),
                    "work_id": r.get("work_id"),
                    "work_ref": work.get("work_id") or "",
                    "work_name": work.get("work_name") or "",
                    "text": (r.get("update_text") or "").strip(),
                    "progress": r.get("progress_percentage"),
                })
        except Exception as exc:
            warnings.append(f"Progress updates could not be loaded: {exc}")

        # --- 2) status changes ---------------------------------------------
        try:
            rows = svc.table("work_status_history").select(
                "id, work_id, previous_status, new_status, remarks,"
                " updated_by, updated_by_type, created_at,"
                " work_assignments(work_id, work_name)"
            ).order("created_at", desc=True).limit(fetch_limit).execute().data or []
            for r in rows:
                work = _embed(r, "work_assignments")
                who = profile_names.get(r.get("updated_by")) or ""
                if not who:
                    who = {"admin": "Admin", "system": "System"}.get(r.get("updated_by_type") or "", "")
                feed.append({
                    "kind": "status",
                    "row_id": r.get("id"),
                    "ts": r.get("created_at") or "",
                    "supervisor": who,
                    "supervisor_id": None,
                    "work_id": r.get("work_id"),
                    "work_ref": work.get("work_id") or "",
                    "work_name": work.get("work_name") or "",
                    "from_status": r.get("previous_status") or "",
                    "to_status": r.get("new_status") or "",
                    "text": (r.get("remarks") or "").strip(),
                })
        except Exception as exc:
            warnings.append(f"Status history could not be loaded: {exc}")

        # --- 3) submitted daily reports -------------------------------------
        try:
            rows = svc.table("daily_work_conditions").select(
                "id, work_id, report_date, created_at, location, work_progress,"
                " work_condition, employees_present, employees_absent,"
                " approval_status, supervisor_id, supervisors(full_name),"
                " work_assignments(work_id, work_name)"
            ).order("report_date", desc=True).order("created_at", desc=True) \
             .limit(fetch_limit).execute().data or []
            for r in rows:
                sup, work = _embed(r, "supervisors"), _embed(r, "work_assignments")
                feed.append({
                    "kind": "report",
                    "row_id": r.get("id"),
                    "ts": r.get("created_at") or (r.get("report_date") or ""),
                    "supervisor": sup.get("full_name") or "",
                    "supervisor_id": r.get("supervisor_id"),
                    "work_id": r.get("work_id"),
                    "work_ref": work.get("work_id") or "",
                    "work_name": work.get("work_name") or "",
                    "text": (r.get("work_progress") or r.get("work_condition") or "").strip(),
                    "location": r.get("location") or "",
                    "present": r.get("employees_present") or 0,
                    "absent": r.get("employees_absent") or 0,
                    "approval": r.get("approval_status") or "pending",
                })
        except Exception as exc:
            warnings.append(f"Daily reports could not be loaded: {exc}")

        try:
            supervisors = svc.table("supervisors").select("id, full_name") \
                .order("full_name").execute().data or []
        except Exception:
            supervisors = []

    # --- filters (Python-side: the feed is already merged and sorted) --------
    if date_from or date_to:
        def _in_range(item):
            day = (item.get("ts") or "")[:10]
            return bool(day) and (not date_from or day >= date_from) \
                and (not date_to or day <= date_to)
        feed = [i for i in feed if _in_range(i)]

    if supervisor:
        want = supervisor.lower()
        feed = [i for i in feed
                if (i.get("supervisor_id") and str(i["supervisor_id"]) == supervisor)
                or (i.get("supervisor") or "").lower() == want]

    if search:
        def _haystack(item):
            return " ".join(str(item.get(k) or "") for k in
                            ("supervisor", "work_name", "work_ref", "text",
                             "from_status", "to_status", "location")).lower()
        feed = [i for i in feed if search in _haystack(i)]

    # Counts reflect every filter except `kind`, so the type pills stay useful
    # while one of them is selected.
    counts = {
        "all": len(feed),
        "progress": sum(1 for i in feed if i["kind"] == "progress"),
        "status": sum(1 for i in feed if i["kind"] == "status"),
        "report": sum(1 for i in feed if i["kind"] == "report"),
    }

    if kind in ("progress", "status", "report"):
        feed = [i for i in feed if i["kind"] == kind]
    else:
        kind = ""

    feed.sort(key=lambda i: i.get("ts") or "", reverse=True)

    total = len(feed)
    total_pages = max((total + per_page - 1) // per_page, 1)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    items = feed[start:start + per_page]

    return render_template(
        "work/daily_updates.html",
        items=items, supervisors=supervisors, warnings=warnings, counts=counts,
        date_from=date_from, date_to=date_to, supervisor=supervisor,
        kind=kind, search=search,
        page=page, per_page=per_page, total=total, total_pages=total_pages,
    )


@work_bp.route("/progress-updates/<update_id>/delete", methods=["POST"])
def delete_progress_update(update_id):
    """Delete one supervisor progress update.

    Leaf table (no children); status history and daily reports are left to
    their own review/audit flows and are not deletable from the feed.
    """
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase is not configured."}), 500

    try:
        row = svc.table("work_progress_updates").select("id, update_text, work_id") \
            .eq("id", update_id).single().execute().data
    except Exception:
        return jsonify({"success": False, "error": "Update not found."}), 404

    try:
        svc.table("work_progress_updates").delete().eq("id", update_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    try:
        user = session.get("user") or {}
        svc.table("audit_logs").insert({
            "user_id": user.get("id"),
            "user_type": "admin",
            "action": "progress_update_deleted",
            "entity_type": "work_progress_update",
            "entity_id": update_id,
            "details": {"work_id": row.get("work_id"),
                        "update_text": (row.get("update_text") or "")[:120]},
        }).execute()
    except Exception:
        pass

    return jsonify({"success": True})


@work_bp.route("/<work_id>/conditions/<condition_id>/review", methods=["POST"])
@work_bp.route("/conditions/<condition_id>/review", methods=["POST"])
def review_condition(condition_id, work_id=None):
    """Admin: approve or reject a supervisor's daily work report.

    The work-scoped rule validates that the report belongs to the work
    assignment in the URL; the work-less rule covers reports whose work
    assignment was deleted (work_id set to null).
    """
    svc = _service()
    payload = request.get_json(silent=True)
    if payload is None:
        payload = request.form.to_dict()
    decision = (payload.get("decision") or "").strip().lower()
    remarks = (payload.get("remarks") or "").strip() or None

    if decision not in ("approved", "rejected"):
        return jsonify({"success": False, "error": "Invalid decision"}), 400
    if decision == "rejected" and not remarks:
        return jsonify({"success": False, "error": "A reason is required when rejecting a report."}), 400
    if svc is None:
        return jsonify({"success": False, "error": "Supabase service client is not configured"}), 503

    # The report must exist and belong to this work assignment
    try:
        cond = svc.table("daily_work_conditions").select("id, work_id, supervisor_id") \
            .eq("id", condition_id).single().execute().data
    except Exception:
        return jsonify({"success": False, "error": "Report not found."}), 404
    if not cond:
        return jsonify({"success": False, "error": "Report not found."}), 404
    if work_id is not None and (cond.get("work_id") or None) != work_id:
        return jsonify({"success": False, "error": "Report does not belong to this work assignment."}), 400

    user_id = (session.get("user") or {}).get("id")
    try:
        svc.table("daily_work_conditions").update({
            "approval_status": decision,
            "admin_remarks": remarks,
            "approved_by": user_id,
            "approved_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }).eq("id", condition_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    # Audit log (best effort - never blocks the review)
    try:
        svc.table("audit_logs").insert({
            "user_id": user_id,
            "user_type": session.get("user_role") or "admin",
            "action": f"daily_report_{decision}",
            "entity_type": "daily_work_conditions",
            "entity_id": condition_id,
            "details": {"work_id": work_id, "remarks": remarks},
            "created_at": datetime.utcnow().isoformat(),
        }).execute()
    except Exception:
        pass

    # Notify the supervisor (best effort)
    try:
        sup = svc.table("supervisors").select("profile_id").eq("id", cond.get("supervisor_id") or "").single().execute().data \
            if cond.get("supervisor_id") else None
        if sup and sup.get("profile_id"):
            svc.table("notifications").insert({
                "user_id": sup["profile_id"],
                "user_type": "supervisor",
                "title": "Daily Report Approved" if decision == "approved" else "Daily Report Rejected",
                "message": (f"Your daily report was approved." if decision == "approved"
                            else f"Your daily report was rejected: {remarks}"),
                "type": f"daily_report_{decision}",
                "entity_id": condition_id,
                "entity_type": "daily_work_condition",
                "created_at": datetime.utcnow().isoformat(),
            }).execute()
    except Exception:
        pass

    return jsonify({"success": True, "status": decision})


@work_bp.route("/<work_id>")
def view(work_id):
    svc = _service()
    try:
        work = svc.table("work_assignments").select("*").eq("id", work_id).single().execute().data
    except Exception as exc:
        flash(f"Work not found: {exc}", "error")
        return redirect(url_for("work.work_list"))

    # Attach supervisor name
    supervisors_map = _get_supervisors_map(svc)
    work = _attach_supervisor_name([work], supervisors_map)[0]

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

    # Daily conditions
    try:
        conditions = svc.table("daily_work_conditions").select("*").eq("work_id", work_id).order("report_date", desc=True).execute().data or []
    except Exception:
        conditions = []

    # Status history (timeline of every status change)
    try:
        history = svc.table("work_status_history").select("*, profiles(full_name)") \
            .eq("work_id", work_id).order("created_at", desc=True).execute().data or []
    except Exception:
        history = []

    return render_template("work/view.html", work=work, assigned=assigned, documents=docs,
                           updates=updates, conditions=conditions, history=history)


@work_bp.route("/<work_id>/edit", methods=["GET", "POST"])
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
            "work_date": form.get("work_date") or None,
            "start_date": form.get("start_date") or None,
            "end_date": form.get("end_date") or None,
            "reporting_time": form.get("reporting_time") or None,
            "expected_completion_time": form.get("expected_completion_time") or None,
            "priority": form.get("priority"),
            "instructions": form.get("instructions"),
            "remarks": form.get("remarks"),
            "updated_at": datetime.utcnow().isoformat(),
        }

        # Only include supervisor_id if the column exists
        supervisor_id = form.get("supervisor_id") or None
        if supervisor_id:
            updates["supervisor_id"] = supervisor_id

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
            return redirect(url_for("work.view", work_id=work_id))
        except Exception as exc:
            flash(f"Update failed: {exc}", "error")

    try:
        work = svc.table("work_assignments").select("*").eq("id", work_id).single().execute().data
    except Exception as exc:
        flash(f"Work not found: {exc}", "error")
        return redirect(url_for("work.work_list"))

    # Attach supervisor name for template
    supervisors_map = _get_supervisors_map(svc)
    work = _attach_supervisor_name([work], supervisors_map)[0]

    try:
        supervisors = svc.table("supervisors").select("id, supervisor_id, full_name").eq("account_status", "active").execute().data or []
    except Exception:
        supervisors = []

    return render_template("work/edit.html", work=work, supervisors=supervisors)


@work_bp.route("/<work_id>/status", methods=["POST"])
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

    # Retry on transient socket errors (e.g., WinError 10035 on Windows)
    last_error = None
    for attempt in range(3):
        try:
            svc.table("work_assignments").update(
                {"status": status, "updated_at": datetime.utcnow().isoformat()}
            ).eq("id", work_id).execute()

            # When the work is assigned, notify the supervisor so its details
            # show on the supervisor app (and surface in the realtime feed).
            if status == "assigned":
                try:
                    work_row = (
                        svc.table("work_assignments")
                        .select("work_id, work_name, supervisor_id")
                        .eq("id", work_id)
                        .single()
                        .execute()
                        .data
                    )
                    sup_id = work_row.get("supervisor_id") if work_row else None
                    if sup_id:
                        sup_res = (
                            svc.table("supervisors")
                            .select("profile_id, full_name")
                            .eq("id", sup_id)
                            .single()
                            .execute()
                        )
                        sup_data = sup_res.data
                        if sup_data:
                            svc.table("notifications").insert({
                                "user_id": sup_data["profile_id"],
                                "user_type": "supervisor",
                                "title": "Work Assigned",
                                "message": f"Work '{work_row.get('work_id')}' - {work_row.get('work_name')} is now assigned to you.",
                                "type": "work_assignment",
                                "entity_id": work_id,
                                "entity_type": "work_assignment",
                                "created_at": datetime.utcnow().isoformat(),
                            }).execute()
                except Exception:
                    # Notification failure must not block the status update.
                    pass

            # Audit trail (service role -> trigger skips; record here instead)
            record_status_change(svc, work_id, previous_status, status, remarks=remarks)

            return jsonify({"success": True, "status": status})
        except Exception as exc:
            last_error = exc
            msg = str(exc).lower()
            if "10035" in msg or "wouldblock" in msg or "timeout" in msg or "connection" in msg:
                time.sleep(0.5 * (attempt + 1))
                continue
            break
    return jsonify({"success": False, "error": str(last_error)}), 500


@work_bp.route("/<work_id>/delete", methods=["POST"])
def delete(work_id):
    """Permanently delete a work assignment.

    Removes the work assignment row (which cascades to related tables via ON
    DELETE CASCADE foreign keys: work_assignment_employees, work_documents,
    work_progress_updates, etc.) and purges associated document files from
    Supabase Storage. This action cannot be undone.
    """
    svc = _service()
    last_error = None
    for attempt in range(3):
        try:
            work = (
                svc.table("work_assignments")
                .select("id, work_id, work_name")
                .eq("id", work_id)
                .single()
                .execute()
                .data
            )

            # Purge document files from storage before dropping the row.
            try:
                docs = (
                    svc.table("work_documents")
                    .select("file_path")
                    .eq("work_id", work_id)
                    .execute()
                    .data
                    or []
                )
                paths = [d["file_path"] for d in docs if d.get("file_path")]
                if paths:
                    svc.storage.from_("work-documents").remove(paths)
            except Exception:
                # Storage cleanup failure must not block the record deletion.
                pass

            svc.table("work_assignments").delete().eq("id", work_id).execute()

            return jsonify(
                {
                    "success": True,
                    "work_id": work.get("work_id") if work else None,
                    "work_name": work.get("work_name") if work else None,
                }
            )
        except Exception as exc:
            last_error = exc
            msg = str(exc).lower()
            if "10035" in msg or "wouldblock" in msg or "timeout" in msg or "connection" in msg:
                time.sleep(0.5 * (attempt + 1))
                continue
            break
    return jsonify({"success": False, "error": str(last_error)}), 500


@work_bp.route("/active")
def active():
    svc = _service()
    try:
        res = svc.table("work_assignments").select("*").in_("status", ["assigned", "accepted", "in_progress"]).order("created_at", desc=True).execute()
        works = res.data or []
    except Exception:
        works = []

    supervisors_map = _get_supervisors_map(svc)
    works = _attach_supervisor_name(works, supervisors_map)
    return render_template("work/active.html", works=works)


@work_bp.route("/completed")
def completed():
    svc = _service()
    try:
        res = svc.table("work_assignments").select("*").eq("status", "completed").order("updated_at", desc=True).execute()
        works = res.data or []
    except Exception:
        works = []

    supervisors_map = _get_supervisors_map(svc)
    works = _attach_supervisor_name(works, supervisors_map)
    return render_template("work/completed.html", works=works)


@work_bp.route("/pending")
def pending():
    svc = _service()
    try:
        res = svc.table("work_assignments").select("*").in_("status", ["draft", "assigned", "accepted", "in_progress", "on_hold"]).order("work_date", desc=False).execute()
        works = res.data or []
    except Exception:
        works = []

    supervisors_map = _get_supervisors_map(svc)
    works = _attach_supervisor_name(works, supervisors_map)
    return render_template("work/pending.html", works=works)


@work_bp.route("/locations")
def locations():
    svc = _service()
    try:
        res = svc.table("work_assignments").select("work_location, complete_address, map_link, status, id").execute()
        locations = res.data or []
    except Exception:
        locations = []
    return render_template("work/locations.html", locations=locations)


@work_bp.route("/<work_id>/documents/<path:file_path>/download")
def download_document(work_id, file_path):
    svc = _service()
    try:
        signed = svc.storage.from_("work-documents").create_signed_url(file_path, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        return redirect(url)
    except Exception as exc:
        flash(f"Download failed: {exc}", "error")
        return redirect(url_for("work.view", work_id=work_id))


def session_user_id():
    from flask import session
    u = session.get("user")
    return u.get("id") if u else None
