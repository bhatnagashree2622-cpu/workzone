"""
WORKZONE - PDF Generation Service
Company-branded PDFs for salary bills and employee reports.
"""
import os
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage,
    HRFlowable,
)

NAVY = HexColor("#0F1C33")
BLUE = HexColor("#2563EB")
LIGHT = HexColor("#F3F5FB")
BORDER = HexColor("#E2E8F0")


def _header_footer(canvas, doc, company_name, tagline):
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, A4[1] - 30 * mm, A4[0], 30 * mm, stroke=0, fill=1)
    canvas.setFillColor(white)
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(15 * mm, A4[1] - 18 * mm, company_name)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(15 * mm, A4[1] - 25 * mm, tagline)
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(15 * mm, 10 * mm, "WORKZONE - Smart Workforce. Better Management.")
    canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_salary_bill_pdf(bill, employee, company):
    """Generate a company-branded salary bill PDF. Returns bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=40 * mm, bottomMargin=20 * mm,
                            title=f"Salary Bill {bill['bill_number']}")
    styles = getSampleStyleSheet()
    story = []

    # Logo / branding (placeholder if no logo)
    logo_path = company.get('logo_path') if company else None
    # We cannot easily fetch signed URL here; use text branding.

    story.append(Paragraph(company.get('name', 'WORKZONE') if company else 'WORKZONE',
                           ParagraphStyle('brand', parent=styles['Heading1'], textColor=NAVY, fontSize=16, spaceAfter=2)))
    story.append(Paragraph(company.get('tagline', 'Smart Workforce. Better Management.') if company else 'Smart Workforce. Better Management.',
                           ParagraphStyle('tagline', parent=styles['Normal'], textColor=BLUE, fontSize=9, spaceAfter=10)))
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER, spaceAfter=10))

    story.append(Paragraph("Salary Bill", ParagraphStyle('title', parent=styles['Heading2'], textColor=NAVY, spaceAfter=6)))

    # Bill info table
    bill_data = [
        ["Bill Number:", bill.get('bill_number', '-'), "Bill Date:", (bill.get('generated_at') or '')[:10]],
        ["Employee:", employee.get('full_name', '-') if employee else '-', "Salary Type:", (bill.get('salary_type') or '').title()],
        ["Employee ID:", employee.get('employee_id', '-') if employee else '-', "Period:", f"{bill.get('start_date')} to {bill.get('end_date')}"],
        ["Department:", employee.get('department', '-') if employee else '-', "Payment Status:", (bill.get('payment_status') or '').title()],
    ]
    t = Table(bill_data, colWidths=[34 * mm, 52 * mm, 30 * mm, 44 * mm])
    t.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('TEXTCOLOR', (0, 0), (0, -1), NAVY),
        ('TEXTCOLOR', (2, 0), (2, -1), NAVY),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('LINEBELOW', (0, 0), (-1, -2), 0.5, BORDER),
    ]))
    story.append(t)
    story.append(Spacer(1, 10))

    # Earnings & deductions
    story.append(Paragraph("Earnings & Deductions", ParagraphStyle('h', parent=styles['Heading3'], textColor=NAVY, spaceAfter=4)))
    rate = bill.get('hourly_rate') or bill.get('daily_rate') or 0
    rows = [
        ["Description", "Amount (₹)"],
        ["Base Computed", f"{bill.get('computed_amount', 0):,.2f}"],
        ["Basic Amount", f"{bill.get('basic_amount', 0):,.2f}"],
        ["Overtime", f"{bill.get('overtime', 0):,.2f}"],
        ["Allowances", f"{bill.get('allowances', 0):,.2f}"],
        ["Bonus", f"{bill.get('bonus', 0):,.2f}"],
        ["Deductions", f"-{bill.get('deductions', 0):,.2f}"],
        ["Advance Payment", f"-{bill.get('advance_payment', 0):,.2f}"],
        ["Previous Balance", f"{bill.get('previous_balance', 0):,.2f}"],
    ]
    rt = Table(rows, colWidths=[120 * mm, 60 * mm])
    rt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), LIGHT),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(rt)
    story.append(Spacer(1, 8))

    final = Table([[f"Final Payable Amount: ₹{bill.get('final_amount', 0):,.2f}"]],
                  colWidths=[180 * mm])
    final.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), NAVY),
        ('TEXTCOLOR', (0, 0), (-1, -1), white),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    story.append(final)
    story.append(Spacer(1, 14))

    if bill.get('remarks'):
        story.append(Paragraph(f"Remarks: {bill['remarks']}", ParagraphStyle('remarks', parent=styles['Normal'], fontSize=8.5, textColor=NAVY)))
        story.append(Spacer(1, 10))

    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=8))
    story.append(Paragraph("Authorized Signature", ParagraphStyle('sig', parent=styles['Normal'], fontSize=8.5, textColor=NAVY, spaceAfter=2)))
    story.append(Paragraph("_________________________", ParagraphStyle('sigline', parent=styles['Normal'], fontSize=8.5, textColor=NAVY)))

    doc.build(story, onFirstPage=lambda c, d: _header_footer(c, d,
        company.get('name', 'WORKZONE') if company else 'WORKZONE',
        company.get('tagline', 'Smart Workforce. Better Management.') if company else 'Smart Workforce. Better Management.'))
    pdf = buffer.getvalue()
    buffer.close()
    return pdf


def generate_employee_report_pdf(report, employee, company, summary):
    """Generate a company-branded employee report PDF. Returns bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=40 * mm, bottomMargin=20 * mm,
                            title=f"Employee Report {report['report_id']}")
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(company.get('name', 'WORKZONE') if company else 'WORKZONE',
                           ParagraphStyle('brand', parent=styles['Heading1'], textColor=NAVY, fontSize=16, spaceAfter=2)))
    story.append(Paragraph(company.get('tagline', 'Smart Workforce. Better Management.') if company else 'Smart Workforce. Better Management.',
                           ParagraphStyle('tagline', parent=styles['Normal'], textColor=BLUE, fontSize=9, spaceAfter=10)))
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER, spaceAfter=10))

    story.append(Paragraph("Employee Report", ParagraphStyle('title', parent=styles['Heading2'], textColor=NAVY, spaceAfter=6)))

    info = [
        ["Employee:", employee.get('full_name', '-') if employee else '-', "Report ID:", report.get('report_id', '-')],
        ["Employee ID:", employee.get('employee_id', '-') if employee else '-', "Period:", f"{report.get('start_date')} to {report.get('end_date')}"],
        ["Department:", employee.get('department', '-') if employee else '-', "Report Type:", (report.get('report_type') or 'summary').title()],
        ["Designation:", employee.get('designation', '-') if employee else '-', "Generated:", (report.get('generated_at') or '')[:16]],
    ]
    t = Table(info, colWidths=[34 * mm, 52 * mm, 30 * mm, 44 * mm])
    t.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('TEXTCOLOR', (0, 0), (0, -1), NAVY),
        ('TEXTCOLOR', (2, 0), (2, -1), NAVY),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('LINEBELOW', (0, 0), (-1, -2), 0.5, BORDER),
    ]))
    story.append(t)
    story.append(Spacer(1, 12))

    story.append(Paragraph("Summary", ParagraphStyle('h', parent=styles['Heading3'], textColor=NAVY, spaceAfter=4)))
    summ = summary or {}
    rows = [
        ["Metric", "Value"],
        ["Present Days", str(summ.get('present_days', 0))],
        ["Absent Days", str(summ.get('absent_days', 0))],
        ["Incomplete Records", str(summ.get('incomplete', 0))],
        ["Total Hours", f"{summ.get('total_hours', 0)} hrs"],
        ["Assigned Work", str(summ.get('total_assigned', 0))],
        ["Completed Work", str(summ.get('completed', 0))],
        ["Pending Work", str(summ.get('pending', 0))],
        ["Completion %", f"{summ.get('completion_percentage', 0)}%"],
        ["Total Payable", f"₹{summ.get('total_payable', 0):,.2f}"],
    ]
    rt = Table(rows, colWidths=[90 * mm, 90 * mm])
    rt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), LIGHT),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('GRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(rt)
    story.append(Spacer(1, 14))

    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=8))
    story.append(Paragraph("Generated by WORKZONE Admin System", ParagraphStyle('foot', parent=styles['Normal'], fontSize=8, textColor=NAVY)))

    doc.build(story, onFirstPage=lambda c, d: _header_footer(c, d,
        company.get('name', 'WORKZONE') if company else 'WORKZONE',
        company.get('tagline', 'Smart Workforce. Better Management.') if company else 'Smart Workforce. Better Management.'))
    pdf = buffer.getvalue()
    buffer.close()
    return pdf
