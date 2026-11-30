"""
WORKZONE - Salary Management Routes
Hourly & daily salary bill generation, history, payments.
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, make_response
from datetime import datetime
import uuid
from collections import defaultdict
from backend.services.pdf_service import generate_salary_bill_pdf
from backend.utils.auth_helpers import get_current_profile_id

salary_bp = Blueprint("salary", __name__, url_prefix="/salary")


def _service():
    return current_app.supabase_service


def _gen_bill_number():
    return "SB" + datetime.utcnow().strftime("%Y%m%d") + uuid.uuid4().hex[:4].upper()


@salary_bp.route("/")
def index():
    return redirect(url_for("salary.dashboard"))


@salary_bp.route("/dashboard")
def dashboard():
    """Salary dashboard with KPIs and charts."""
    svc = _service()
    stats = {}
    try:
        res = svc.table("salary_bills").select("final_amount", "payment_status").execute()
        bills = res.data or []
        total = sum(float(b.get("final_amount") or 0) for b in bills)
        paid = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") == "paid")
        pending = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") != "paid")
        stats["total_expense"] = round(total, 2)
        stats["paid_amount"] = round(paid, 2)
        stats["pending_amount"] = round(pending, 2)
        stats["total_bills"] = len(bills)
        stats["paid_bills"] = len([b for b in bills if b.get("payment_status") == "paid"])
        stats["pending_bills"] = len([b for b in bills if b.get("payment_status") != "paid"])
    except Exception:
        stats = {"total_expense": 0, "paid_amount": 0, "pending_amount": 0, "total_bills": 0, "paid_bills": 0, "pending_bills": 0}

    try:
        res = svc.table("employees").select("id", count="exact").eq("employment_status", "active").execute()
        stats["active_employees"] = res.count or 0
    except Exception:
        stats["active_employees"] = 0

    try:
        res = svc.table("salary_bills").select("payment_status", count="exact").eq("payment_status", "unpaid").execute()
        stats["awaiting_payment"] = res.count or 0
    except Exception:
        stats["awaiting_payment"] = 0

    # Monthly trend
    try:
        res = svc.table("salary_bills").select("final_amount, generated_at").execute()
        bills = res.data or []
        monthly = defaultdict(float)
        for b in bills:
            ga = b.get("generated_at")
            if ga:
                key = ga[:7]
                monthly[key] += float(b.get("final_amount") or 0)
        stats["monthly_trend"] = {
            "labels": sorted(monthly.keys()),
            "data": [round(monthly[k], 2) for k in sorted(monthly.keys())],
        }
    except Exception:
        stats["monthly_trend"] = {"labels": [], "data": []}

    # Chart data for paid vs pending doughnut
    try:
        paid = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") == "paid")
        pending = sum(float(b.get("final_amount") or 0) for b in bills if b.get("payment_status") != "paid")
        salary_chart_data = [round(paid, 2), round(pending, 2)]
    except Exception:
        salary_chart_data = [0, 0]

    # Recent bills
    try:
        res = svc.table("salary_bills").select("*, employees(*)").order("created_at", desc=True).limit(5).execute()
        recent_bills = res.data or []
    except Exception:
        recent_bills = []

    return render_template("salary/dashboard.html", stats=stats, salary_chart_data=salary_chart_data, recent={"bills": recent_bills})


@salary_bp.route("/generate", methods=["GET", "POST"])
def generate():
    svc = _service()
    if request.method == "POST":
        form = request.form
        salary_type = form.get("salary_type")  # hourly or daily
        employee_id = form.get("employee_id")
        start_date = form.get("start_date")
        end_date = form.get("end_date")
        rate = float(form.get("rate") or 0)
        basic = float(form.get("basic_amount") or 0)
        overtime = float(form.get("overtime") or 0)
        allowances = float(form.get("allowances") or 0)
        bonus = float(form.get("bonus") or 0)
        deductions = float(form.get("deductions") or 0)
        advance = float(form.get("advance_payment") or 0)
        previous_balance = float(form.get("previous_balance") or 0)
        payment_status = form.get("payment_status", "unpaid")
        remarks = form.get("remarks")

        # Derive hours / days from attendance if not provided
        total_hours = float(form.get("total_hours") or 0)
        total_days = float(form.get("total_days") or 0)

        if not all([salary_type, employee_id, start_date, end_date]):
            flash("Employee, salary type and period are required.", "error")
            return redirect(url_for("salary.generate"))

        # Resolve generated_by to a valid profiles.id (not auth.users.id)
        generated_by = get_current_profile_id(svc)

        # Compute amount based on type
        if salary_type == "hourly":
            computed = total_hours * rate
        else:
            computed = total_days * rate

        final_payable = round(computed + basic + overtime + allowances + bonus - deductions - advance + previous_balance, 2)

        bill_number = _gen_bill_number()

        try:
            bill = svc.table("salary_bills").insert({
                "bill_number": bill_number,
                "employee_id": employee_id,
                "salary_type": salary_type,
                "start_date": start_date,
                "end_date": end_date,
                "total_hours": total_hours,
                "total_days": total_days,
                "hourly_rate": rate if salary_type == "hourly" else None,
                "daily_rate": rate if salary_type == "daily" else None,
                "basic_amount": basic,
                "overtime": overtime,
                "allowances": allowances,
                "bonus": bonus,
                "deductions": deductions,
                "advance_payment": advance,
                "previous_balance": previous_balance,
                "computed_amount": round(computed, 2),
                "final_amount": final_payable,
                "payment_status": payment_status,
                "remarks": remarks,
                "generated_by": generated_by,
                "generated_at": datetime.utcnow().isoformat(),
                "status": "generated",
            }).execute()
            bill_data = bill.data[0] if bill.data else None

            # Bill item breakdown
            if bill_data:
                svc.table("salary_bill_items").insert({
                    "salary_bill_id": bill_data["id"],
                    "employee_id": employee_id,
                    "salary_type": salary_type,
                    "rate": rate,
                    "hours": total_hours,
                    "days": total_days,
                    "amount": round(computed, 2),
                }).execute()

            flash(f"Salary bill {bill_number} generated: ₹{final_payable}", "success")
            return redirect(url_for("salary.view", bill_id=bill_data["id"]))
        except Exception as exc:
            flash(f"Failed to generate salary bill: {exc}", "error")

    # GET - load employees + rates
    try:
        employees = svc.table("employees").select("id, employee_id, full_name").eq("employment_status", "active").order("full_name").execute().data or []
        rates = svc.table("salary_rates").select("*").order("created_at", desc=True).execute().data or []
    except Exception:
        employees, rates = [], []

    return render_template("salary/generate.html", employees=employees, rates=rates)


@salary_bp.route("/<bill_id>")
def view(bill_id):
    svc = _service()
    try:
        bill = svc.table("salary_bills").select("*, employees(*)").eq("id", bill_id).single().execute().data
    except Exception as exc:
        flash(f"Bill not found: {exc}", "error")
        return redirect(url_for("salary.bill_history"))

    # Signed PDF URL if exists
    pdf_url = None
    if bill.get("pdf_path"):
        try:
            signed = svc.storage.from_("salary-bills").create_signed_url(bill["pdf_path"], 3600)
            pdf_url = signed.get("signedURL") or signed.get("signedUrl")
        except Exception:
            pdf_url = None

    return render_template("salary/view.html", bill=bill, pdf_url=pdf_url)


@salary_bp.route("/bill-history")
def bill_history():
    svc = _service()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "").strip()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 10))

    try:
        query = svc.table("salary_bills").select("*, employees(full_name, employee_id)")
        if search:
            query = query.ilike("employees.full_name", f"%{search}%")
        if status:
            query = query.eq("payment_status", status)

        count_res = svc.table("salary_bills").select("id", count="exact").execute()
        total = count_res.count or 0
        start = (page - 1) * per_page
        res = query.order("generated_at", desc=True).range(start, start + per_page - 1).execute()
        bills = res.data or []
    except Exception as exc:
        flash(f"Failed to load bills: {exc}", "error")
        bills = []
        total = 0

    total_pages = max((total + per_page - 1) // per_page, 1)
    return render_template("salary/history.html", bills=bills, search=search, status=status,
                           page=page, per_page=per_page, total=total, total_pages=total_pages)


@salary_bp.route("/<bill_id>/delete", methods=["POST"])
def delete(bill_id):
    """Delete a salary bill.

    salary_bill_items and salary_payments reference salary_bills(id) with
    `on delete cascade`, so the line items and payment records go with it.
    """
    svc = _service()
    if svc is None:
        return jsonify({"success": False, "error": "Supabase is not configured."}), 500

    try:
        bill = svc.table("salary_bills").select("id, bill_number, final_amount") \
            .eq("id", bill_id).single().execute().data
    except Exception:
        return jsonify({"success": False, "error": "Salary bill not found."}), 404

    try:
        svc.table("salary_bills").delete().eq("id", bill_id).execute()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    return jsonify({"success": True})


@salary_bp.route("/<bill_id>/record-payment", methods=["POST"])
def record_payment(bill_id):
    svc = _service()
    form = request.form
    amount = float(form.get("amount") or 0)
    payment_date = form.get("payment_date") or datetime.utcnow().date().isoformat()
    method = form.get("method")
    reference = form.get("reference")

    try:
        svc.table("salary_payments").insert({
            "salary_bill_id": bill_id,
            "amount": amount,
            "payment_date": payment_date,
            "method": method,
            "reference": reference,
            "recorded_by": get_current_profile_id(svc),
            "created_at": datetime.utcnow().isoformat(),
        }).execute()

        # Update bill status
        bill = svc.table("salary_bills").select("final_amount").eq("id", bill_id).single().execute().data
        new_status = "paid" if amount >= float(bill.get("final_amount", 0)) else "partially_paid"
        svc.table("salary_bills").update({"payment_status": new_status}).eq("id", bill_id).execute()

        flash("Payment recorded.", "success")
    except Exception as exc:
        flash(f"Failed to record payment: {exc}", "error")
    return redirect(url_for("salary.view", bill_id=bill_id))


@salary_bp.route("/preview", methods=["POST"])
def preview():
    """Calculate breakdown before bill generation (AJAX)."""
    data = request.json or {}
    salary_type = data.get("salary_type")
    rate = float(data.get("rate") or 0)
    hours = float(data.get("hours") or 0)
    days = float(data.get("days") or 0)
    basic = float(data.get("basic") or 0)
    overtime = float(data.get("overtime") or 0)
    allowances = float(data.get("allowances") or 0)
    bonus = float(data.get("bonus") or 0)
    deductions = float(data.get("deductions") or 0)
    advance = float(data.get("advance") or 0)
    previous = float(data.get("previous") or 0)

    computed = hours * rate if salary_type == "hourly" else days * rate
    final = round(computed + basic + overtime + allowances + bonus - deductions - advance + previous, 2)

    return jsonify({
        "computed": round(computed, 2),
        "basic": round(basic, 2),
        "overtime": round(overtime, 2),
        "allowances": round(allowances, 2),
        "bonus": round(bonus, 2),
        "deductions": round(deductions, 2),
        "advance": round(advance, 2),
        "previous_balance": round(previous, 2),
        "final_amount": final,
    })


@salary_bp.route("/<bill_id>/generate-pdf", methods=["POST"])
def generate_pdf(bill_id):
    """Generate a company-branded salary bill PDF and store it in Supabase."""
    svc = _service()
    try:
        bill = svc.table("salary_bills").select("*, employees(*)").eq("id", bill_id).single().execute().data
        if not bill:
            flash("Bill not found.", "error")
            return redirect(url_for("salary.bill_history"))
        employee = bill.get("employees") or {}
        company = {}
        try:
            comp = svc.table("company_settings").select("*").limit(1).execute().data
            company = comp[0] if comp else {}
        except Exception:
            company = {}

        pdf_bytes = generate_salary_bill_pdf(bill, employee, company)
        path = f"salary-bills/{bill_id}.pdf"
        svc.storage.from_("salary-bills").upload(path, pdf_bytes, {"content-type": "application/pdf"})
        svc.table("salary_bills").update({"pdf_path": path}).eq("id", bill_id).execute()
        flash("Salary bill PDF generated.", "success")
    except Exception as exc:
        flash(f"PDF generation failed: {exc}", "error")
    return redirect(url_for("salary.view", bill_id=bill_id))


@salary_bp.route("/<bill_id>/download-pdf")
def download_pdf(bill_id):
    svc = _service()
    try:
        bill = svc.table("salary_bills").select("pdf_path").eq("id", bill_id).single().execute().data
        path = bill.get("pdf_path") if bill else None
        if not path:
            flash("No PDF available. Generate it first.", "error")
            return redirect(url_for("salary.view", bill_id=bill_id))
        signed = svc.storage.from_("salary-bills").create_signed_url(path, 3600)
        url = signed.get("signedURL") or signed.get("signedUrl")
        return redirect(url)
    except Exception as exc:
        flash(f"Download failed: {exc}", "error")
        return redirect(url_for("salary.bill_history"))


def session_user_id():
    from flask import session
    u = session.get("user")
    return u.get("id") if u else None
