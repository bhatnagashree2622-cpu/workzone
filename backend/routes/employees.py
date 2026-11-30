"""
WORKZONE - Employee Management Routes
Add, list, view, edit, deactivate employees and manage documents.
"""
"""
WORKZONE - Employee Management Routes
Add, list, view, edit, deactivate employees and manage documents.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, send_file
from datetime import datetime
import uuid
import time
from backend.utils.auth_helpers import get_current_profile_id
from backend.utils.uploads import validate_and_read, safe_display_name, \
    content_type_for, DOCUMENT_EXTENSIONS, IMAGE_EXTENSIONS, MAX_DOCUMENT_BYTES

employees_bp = Blueprint("employees", __name__, url_prefix="/employees")


def _service():
    return current_app.supabase_service


def _anon():
    return current_app.supabase_anon


def _gen_employee_id():
    return "EMP" + uuid.uuid4().hex[:8].upper()


def _get_departments_map(svc):
    """Fetch all departments and return dict keyed by name."""
    try:
        depts = svc.table("departments").select("name").execute().data or []
        return {d["name"]: d for d in depts}
    except Exception:
        return {}


def _get_supervisors_map(svc):
    """Fetch all active supervisors and return dict keyed by id."""
    try:
        sups = svc.table("supervisors").select("id, full_name").eq("account_status", "active").execute().data or []
        return {s["id"]: s for s in sups}
    except Exception:
        return {}


def _attach_supervisor_name(emps, supervisors_map):
    """Attach supervisor full_name to each employee dict."""
    for e in emps:
        sup_id = e.get("assigned_supervisor")
        if sup_id and sup_id in supervisors_map:
            e["supervisor_name"] = supervisors_map[sup_id]["full_name"]
        else:
            e["supervisor_name"] = None
    return emps


def signed_storage_url(svc, bucket, path, expires=3600):
    """Return a time-limited signed URL for a private bucket object.

    All WORKZONE buckets are private (public=false), so a raw storage path
    can never be used directly as an <img src>. Returns None when the object
    cannot be signed so callers can fall back to a placeholder instead of
    rendering a broken image.
    """
    if not path or svc is None:
        return None
    try:
        signed = svc.storage.from_(bucket).create_signed_url(path, expires)
        return signed.get("signedURL") or signed.get("signedUrl") or None
    except Exception:
        return None


def _sign_documents(svc, docs):
    """Attach preview/download signed URLs to each document row."""
    for d in docs or []:
        d["download_url"] = signed_storage_url(
            svc, "employee-documents", d.get("file_path"))
        mime = (d.get("mime_type") or "").lower()
        # Inline preview only for browser-renderable types.
        d["preview_url"] = (
            d["download_url"]
            if (mime.startswith("image/") or mime == "application/pdf")
            else None
        )
        d["is_image"] = mime.startswith("image/")
        d["is_pdf"] = mime == "application/pdf"
        size = d.get("file_size")
        d["size_label"] = (
            f"{size / (1024 * 1024):.1f} MB" if size and size >= 1024 * 1024
            else f"{size / 1024:.0f} KB" if size else "—"
        )
    return docs


@employees_bp.route("/")
def employees_list():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    department = (request.args.get("department") or "").strip()
    status = (request.args.get("status") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 10))

    # Build query without FK-dependent joins; merge in Python
    try:
        query = svc.table("employees").select("*")
        if search:
            query = query.ilike("full_name", f"%{search}%")
        if department:
            query = query.eq("department", department)
        if status:
            query = query.eq("employment_status", status)

        count_res = svc.table("employees").select("id", count="exact").execute()
        total = count_res.count or 0

        start = (page - 1) * per_page
        res = query.order("created_at", desc=True).range(start, start + per_page - 1).execute()
        employees = res.data or []
    except Exception as exc:
        flash(f"Failed to load employees: {exc}", "error")
        employees = []
        total = 0

    # Attach supervisor names
    supervisors_map = _get_supervisors_map(svc)
    employees = _attach_supervisor_name(employees, supervisors_map)

    # Profile photos live in a private bucket -> render signed URLs only for
    # the rows that actually have one (avoids N pointless signing calls).
    for e in employees:
        e["photo_url"] = (
            signed_storage_url(svc, "employee-photos", e.get("photo_path"))
            if e.get("photo_path") else None
        )

    # Filter options - fetch departments separately
    try:
        depts = svc.table("departments").select("name").execute().data or []
        departments = [d["name"] for d in depts]
    except Exception:
        departments = []

    total_pages = max((total + per_page - 1) // per_page, 1)

    return render_template(
        "employees/list.html",
        employees=employees,
        departments=departments,
        search=search,
        department=department,
        status=status,
        page=page,
        per_page=per_page,
        total=total,
        total_pages=total_pages,
    )


@employees_bp.route("/add", methods=["GET", "POST"])
def add():
    svc = _service()
    if request.method == "POST":
        form = request.form
        employee_id = form.get("employee_id") or _gen_employee_id()

        data = {
            "employee_id": employee_id,
            "full_name": form.get("full_name"),
            "date_of_birth": form.get("date_of_birth") or None,
            "gender": form.get("gender") or None,
            "mobile_number": form.get("mobile_number"),
            "alternate_phone": form.get("alternate_phone") or None,
            "email": form.get("email") or None,
            "address": form.get("address"),
            "city": form.get("city"),
            "state": form.get("state"),
            "pin_code": form.get("pin_code"),
            "joining_date": form.get("joining_date"),
            "department": form.get("department"),
            "designation": form.get("designation"),
            "employee_type": form.get("employee_type"),
            "assigned_supervisor": form.get("assigned_supervisor") or None,
            "employment_status": form.get("employment_status", "active"),
            "emergency_contact": form.get("emergency_contact") or None,
            "emergency_phone": form.get("emergency_phone") or None,
            "remarks": form.get("remarks") or None,
        }

        # --- Profile photo -------------------------------------------------
        # The "Employee Photograph" pick doubles as the profile photo. It is
        # uploaded to the PRIVATE employee-photos bucket and only the storage
        # PATH is persisted in employees.photo_path (never a URL, never a
        # browser blob: those expire and would break the profile page).
        photo_path = None
        photo_error = None
        photo_file = request.files.get("doc_photograph")
        if photo_file and photo_file.filename:
            p_ext, p_ct, p_bytes, p_err = validate_and_read(
                photo_file, extensions=DOCUMENT_EXTENSIONS,
                max_bytes=MAX_DOCUMENT_BYTES)
            if p_err:
                photo_error = f"Profile photo: {p_err}"
            elif p_ext in IMAGE_EXTENSIONS:
                photo_path = f"employee-photos/{employee_id}_{uuid.uuid4().hex}.{p_ext}"
                try:
                    svc.storage.from_("employee-photos").upload(photo_path, p_bytes, {
                        "content-type": content_type_for(p_ext),
                        "upsert": "false",
                    })
                except Exception as exc:
                    photo_path = None
                    photo_error = f"Profile photo upload failed: {exc}"
            else:
                photo_error = (
                    "Profile photo skipped: .%s is not an image "
                    "(use JPG or PNG)." % p_ext)
            # Rewind - the document loop below reads the same FileStorage.
            try:
                photo_file.stream.seek(0)
            except Exception:
                pass
        if photo_path:
            data["photo_path"] = photo_path

        try:
            res = svc.table("employees").insert(data).execute()
            emp = res.data[0] if res.data else None

            if not emp:
                if photo_path:
                    try:
                        svc.storage.from_("employee-photos").remove([photo_path])
                    except Exception:
                        pass
                flash("Failed to create employee record.", "error")
                return redirect(url_for("employees.add"))

            # Upload mandatory documents to Supabase Storage
            doc_fields = [
                ("doc_photograph", "photograph"),
                ("doc_identity", "identity_proof"),
                ("doc_address", "address_proof"),
                ("doc_joining", "joining_documents"),
                ("doc_other", "other"),
            ]
            uploaded_count = 0
            upload_errors = []
            if photo_error:
                upload_errors.append(photo_error)
            for field_name, doc_type in doc_fields:
                file = request.files.get(field_name)
                if file and file.filename:
                    ext, content_type, file_bytes, error = validate_and_read(
                        file, extensions=DOCUMENT_EXTENSIONS,
                        max_bytes=MAX_DOCUMENT_BYTES)
                    if error:
                        upload_errors.append(f"{file.filename}: {error}")
                        continue
                    path = f"employee-documents/{emp['id']}/{doc_type}/{uuid.uuid4().hex}.{ext}"
                    try:
                        svc.storage.from_("employee-documents").upload(path, file_bytes, {
                            "content-type": content_type,
                            "upsert": "false",
                        })
                        svc.table("employee_documents").insert({
                            "employee_id": emp["id"],
                            "document_type": doc_type,
                            "file_name": safe_display_name(file.filename),
                            "file_path": path,
                            "file_size": len(file_bytes),
                            "mime_type": content_type,
                            "uploaded_by": get_current_profile_id(svc),
                        }).execute()
                        uploaded_count += 1
                    except Exception as exc:
                        upload_errors.append(f"{file.filename}: {exc}")

            # Employee row is created either way; report upload results
            # separately so a storage failure is never silent.
            flash(
                f"Employee added successfully. {uploaded_count} document(s) "
                f"uploaded{' and profile photo set' if photo_path else ''}.",
                "success")
            if upload_errors:
                flash("Upload issues: " + "; ".join(upload_errors[:5]), "error")

            if emp:
                return redirect(url_for("employees.view", employee_id=emp["id"]))
            else:
                return redirect(url_for("employees.add"))
        except Exception as exc:
            # The row was never created - do not leave the already-uploaded
            # profile photo behind as an orphaned object.
            if photo_path:
                try:
                    svc.storage.from_("employee-photos").remove([photo_path])
                except Exception:
                    pass
            flash(f"Failed to add employee: {exc}", "error")

    # GET - load dropdowns
    try:
        departments = svc.table("departments").select("name").execute().data or []
        supervisors = svc.table("supervisors").select("id, full_name").eq("account_status", "active").execute().data or []
    except Exception:
        departments = []
        supervisors = []

    # Pre-generate employee ID
    gen_employee_id = "EMP" + uuid.uuid4().hex[:8].upper()

    return render_template("employees/add.html",
                           departments=[d["name"] for d in departments],
                           supervisors=supervisors,
                           gen_employee_id=gen_employee_id)


@employees_bp.route("/<employee_id>")
def view(employee_id):
    svc = _service()
    try:
        emp = svc.table("employees").select("*").eq("id", employee_id).single().execute().data
    except Exception as exc:
        flash(f"Employee not found: {exc}", "error")
        return redirect(url_for("employees.employees_list"))

    # Attach supervisor name
    supervisors_map = _get_supervisors_map(svc)
    emp = _attach_supervisor_name([emp], supervisors_map)[0]

    # Profile photo: buckets are private, so the stored path must be turned
    # into a short-lived signed URL before it can be rendered.
    emp["photo_url"] = signed_storage_url(
        svc, "employee-photos", emp.get("photo_path"))

    # Documents (with signed preview/download URLs)
    try:
        docs = svc.table("employee_documents").select("*").eq("employee_id", employee_id).order("uploaded_at", desc=True).execute().data or []
        doc_error = None
    except Exception as exc:
        docs = []
        doc_error = str(exc)
    _sign_documents(svc, docs)

    # Work assignments
    try:
        works = svc.table("work_assignment_employees").select("*, work_assignments(*)").eq("employee_id", employee_id).execute().data or []
    except Exception:
        works = []

    # Attendance summary
    try:
        att = svc.table("attendance_events").select("attendance_type, timestamp").eq("employee_id", employee_id).order("timestamp", desc=True).limit(10).execute().data or []
    except Exception:
        att = []

    # Salary bills
    try:
        bills = svc.table("salary_bill_items").select("*, salary_bills(*)").eq("employee_id", employee_id).execute().data or []
    except Exception:
        bills = []

    return render_template("employees/view.html",
                           employee=emp,
                           documents=docs,
                           doc_error=doc_error,
                           works=works,
                           attendance=att,
                           bills=bills)


@employees_bp.route("/<employee_id>/edit", methods=["GET", "POST"])
def edit(employee_id):
    svc = _service()
    if request.method == "POST":
        form = request.form
        updates = {
            "full_name": form.get("full_name"),
            "date_of_birth": form.get("date_of_birth") or None,
            "gender": form.get("gender") or None,
            "mobile_number": form.get("mobile_number"),
            "alternate_phone": form.get("alternate_phone") or None,
            "email": form.get("email") or None,
            "address": form.get("address"),
            "city": form.get("city"),
            "state": form.get("state"),
            "pin_code": form.get("pin_code"),
            "joining_date": form.get("joining_date"),
            "department": form.get("department"),
            "designation": form.get("designation"),
            "employee_type": form.get("employee_type"),
            "assigned_supervisor": form.get("assigned_supervisor") or None,
            "employment_status": form.get("employment_status"),
            "emergency_contact": form.get("emergency_contact") or None,
            "emergency_phone": form.get("emergency_phone") or None,
            "remarks": form.get("remarks") or None,
            "updated_at": datetime.utcnow().isoformat(),
        }
        try:
            svc.table("employees").update(updates).eq("id", employee_id).execute()

            # Optional profile-photo replacement (edit form is multipart).
            photo_file = request.files.get("photo")
            photo_msg = None
            if photo_file and photo_file.filename:
                ext, content_type, file_bytes, perr = validate_and_read(
                    photo_file, extensions=IMAGE_EXTENSIONS,
                    max_bytes=MAX_DOCUMENT_BYTES)
                if perr:
                    photo_msg = f"Photo not updated: {perr}"
                else:
                    try:
                        old = (svc.table("employees").select("photo_path")
                               .eq("id", employee_id).single()
                               .execute().data or {})
                        new_path = (
                            f"employee-photos/{employee_id}_"
                            f"{uuid.uuid4().hex}.{ext}")
                        svc.storage.from_("employee-photos").upload(
                            new_path, file_bytes,
                            {"content-type": content_type, "upsert": "false"})
                        svc.table("employees").update({
                            "photo_path": new_path,
                            "updated_at": datetime.utcnow().isoformat(),
                        }).eq("id", employee_id).execute()
                        if old.get("photo_path"):
                            try:
                                svc.storage.from_("employee-photos").remove(
                                    [old["photo_path"]])
                            except Exception:
                                pass
                    except Exception as exc:
                        photo_msg = f"Photo not updated: {exc}"

            flash(photo_msg or "Employee updated successfully.",
                  "error" if photo_msg else "success")
            return redirect(url_for("employees.view", employee_id=employee_id))
        except Exception as exc:
            flash(f"Update failed: {exc}", "error")

    try:
        emp = svc.table("employees").select("*").eq("id", employee_id).single().execute().data
    except Exception as exc:
        flash(f"Employee not found: {exc}", "error")
        return redirect(url_for("employees.employees_list"))

    # Attach supervisor name for template
    supervisors_map = _get_supervisors_map(svc)
    emp = _attach_supervisor_name([emp], supervisors_map)[0]

    try:
        departments = svc.table("departments").select("name").execute().data or []
        supervisors = svc.table("supervisors").select("id, full_name").eq("account_status", "active").execute().data or []
    except Exception:
        departments = []
        supervisors = []

    return render_template("employees/edit.html",
                           employee=emp,
                           departments=[d["name"] for d in departments],
                           supervisors=supervisors)


@employees_bp.route("/<employee_id>/toggle-status", methods=["POST"])
def toggle_status(employee_id):
    svc = _service()
    try:
        emp = svc.table("employees").select("employment_status").eq("id", employee_id).single().execute().data
        new_status = "inactive" if emp.get("employment_status") == "active" else "active"
        svc.table("employees").update({"employment_status": new_status, "updated_at": datetime.utcnow().isoformat()}).eq("id", employee_id).execute()
        return jsonify({"success": True, "status": new_status})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@employees_bp.route("/<employee_id>/delete", methods=["POST"])
def delete(employee_id):
    """Permanently delete an employee record.

    Removes the employee row (which cascades to related tables via ON
    DELETE CASCADE foreign keys: documents, work assignments, attendance,
    salary, reports, etc.) and purges associated document files from
    Supabase Storage. This action cannot be undone.
    """
    svc = _service()
    last_error = None
    for attempt in range(3):
        try:
            emp = (
                svc.table("employees")
                .select("id, employee_id, full_name")
                .eq("id", employee_id)
                .single()
                .execute()
                .data
            )

            # Purge document files from storage before dropping the row.
            try:
                docs = (
                    svc.table("employee_documents")
                    .select("file_path")
                    .eq("employee_id", employee_id)
                    .execute()
                    .data
                    or []
                )
                paths = [d["file_path"] for d in docs if d.get("file_path")]
                if paths:
                    svc.storage.from_("employee-documents").remove(paths)
            except Exception:
                # Storage cleanup failure must not block the record deletion.
                pass

            svc.table("employees").delete().eq("id", employee_id).execute()

            return jsonify(
                {
                    "success": True,
                    "employee_id": emp.get("employee_id") if emp else None,
                    "full_name": emp.get("full_name") if emp else None,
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


@employees_bp.route("/<employee_id>/documents", methods=["POST"])
def upload_document(employee_id):
    """Upload an employee document to private Supabase Storage."""
    svc = _service()
    file = request.files.get("file")
    doc_type = (request.form.get("document_type") or "other").strip()
    if not file:
        return jsonify({"success": False, "error": "No file provided"}), 400

    # Extension allow-list + size limit + forced Content-Type
    ext, content_type, file_bytes, error = validate_and_read(
        file, extensions=DOCUMENT_EXTENSIONS, max_bytes=MAX_DOCUMENT_BYTES)
    if error:
        return jsonify({"success": False, "error": error}), 400
    if svc is None:
        return jsonify({"success": False, "error": "Supabase service client is not configured"}), 503

    path = f"employee-documents/{employee_id}/{uuid.uuid4().hex}.{ext}"

    try:
        svc.storage.from_("employee-documents").upload(path, file_bytes, {
            "content-type": content_type,
            "upsert": "false",
        })
        # Create signed URL for preview (valid 1 hour)
        signed = svc.storage.from_("employee-documents").create_signed_url(path, 3600)
        signed_url = signed.get("signedURL") or signed.get("signedUrl")

        svc.table("employee_documents").insert({
            "employee_id": employee_id,
            "document_type": doc_type,
            "file_name": safe_display_name(file.filename),
            "file_path": path,
            "file_size": len(file_bytes),
            "mime_type": content_type,
            "uploaded_by": get_current_profile_id(svc),
        }).execute()
        return jsonify({"success": True, "file_path": path, "signed_url": signed_url})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@employees_bp.route("/<employee_id>/photo", methods=["POST"])
def upload_photo(employee_id):
    """Replace an employee's profile photo (private employee-photos bucket).

    Stores only the storage PATH in employees.photo_path; the previous file
    is removed so no orphaned objects accumulate.
    """
    svc = _service()
    file = request.files.get("photo")
    if not file or not file.filename:
        return jsonify({"success": False, "error": "No photo provided"}), 400

    ext, content_type, file_bytes, error = validate_and_read(
        file, extensions=IMAGE_EXTENSIONS, max_bytes=MAX_DOCUMENT_BYTES)
    if error:
        return jsonify({"success": False, "error": error}), 400

    try:
        emp = (svc.table("employees").select("photo_path")
               .eq("id", employee_id).single().execute().data or {})
    except Exception as exc:
        return jsonify({"success": False, "error": f"Employee not found: {exc}"}), 404

    old_path = emp.get("photo_path")
    new_path = f"employee-photos/{employee_id}_{uuid.uuid4().hex}.{ext}"

    try:
        svc.storage.from_("employee-photos").upload(new_path, file_bytes, {
            "content-type": content_type,
            "upsert": "false",
        })
    except Exception as exc:
        return jsonify({"success": False, "error": f"Upload failed: {exc}"}), 500

    try:
        svc.table("employees").update({
            "photo_path": new_path,
            "updated_at": datetime.utcnow().isoformat(),
        }).eq("id", employee_id).execute()
    except Exception as exc:
        # Roll the new object back so storage and the row cannot diverge.
        try:
            svc.storage.from_("employee-photos").remove([new_path])
        except Exception:
            pass
        return jsonify({"success": False, "error": f"Save failed: {exc}"}), 500

    # Best-effort cleanup of the replaced photo (never blocks the response).
    if old_path and old_path != new_path:
        try:
            svc.storage.from_("employee-photos").remove([old_path])
        except Exception:
            pass

    url = signed_storage_url(svc, "employee-photos", new_path)
    return jsonify({"success": True, "photo_path": new_path, "photo_url": url})


@employees_bp.route("/<employee_id>/documents/<doc_id>/delete", methods=["POST"])
def delete_document(employee_id, doc_id):
    """Delete one document row and its stored object."""
    svc = _service()
    try:
        doc = (svc.table("employee_documents")
               .select("id, file_path").eq("id", doc_id)
               .eq("employee_id", employee_id).single().execute().data)
    except Exception:
        return jsonify({"success": False, "error": "Document not found"}), 404

    try:
        svc.table("employee_documents").delete().eq("id", doc_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": f"Delete failed: {exc}"}), 500

    path = doc.get("file_path")
    if path:
        try:
            svc.storage.from_("employee-documents").remove([path])
        except Exception:
            pass  # Row is gone; orphan cleanup is non-fatal.

    return jsonify({"success": True})


@employees_bp.route("/documents/<path:file_path>/download")
def download_document(file_path):
    svc = _service()
    try:
        signed = svc.storage.from_("employee-documents").create_signed_url(file_path, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        return redirect(url)
    except Exception as exc:
        flash(f"Download failed: {exc}", "error")
        return redirect(url_for("employees.employees_list"))


@employees_bp.route("/export/excel")
def export_excel():
    svc = _service()
    try:
        res = svc.table("employees").select("*").order("created_at", desc=True).execute()
        employees = res.data or []
    except Exception as exc:
        flash(f"Export failed: {exc}", "error")
        return redirect(url_for("employees.employees_list"))

    import openpyxl
    from io import BytesIO
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Employees"
    headers = ["Employee ID", "Full Name", "Email", "Mobile", "Department", "Designation", "Joining Date", "Status"]
    ws.append(headers)
    for e in employees:
        ws.append([e.get("employee_id"), e.get("full_name"), e.get("email"), e.get("mobile_number"),
                   e.get("department"), e.get("designation"), e.get("joining_date"), e.get("employment_status")])
    # Save to BytesIO buffer
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name="workzone_employees.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def session_user_id():
    from flask import session
    u = session.get("user")
    return u.get("id") if u else None
