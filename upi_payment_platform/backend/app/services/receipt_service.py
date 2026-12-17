from datetime import timedelta, timezone
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from ..models import Payment, User

IST = timezone(timedelta(hours=5, minutes=30))


def _format_inr(paise: int) -> str:
    return f"INR {paise / 100:,.2f}"


def generate_payment_receipt_pdf(payment: Payment, owner: User) -> bytes:
    """Render an itemized PDF payment receipt for verified paid/refunded payments."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Header band
    pdf.setFillColor(colors.HexColor("#0F172A"))
    pdf.rect(0, height - 34 * mm, width, 34 * mm, fill=True, stroke=False)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(20 * mm, height - 16 * mm, "UPI Payment Link Platform")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(20 * mm, height - 24 * mm, "Official Payment Receipt (Authorized Aggregator Integration)")

    # Status pill
    pdf.setFillColor(colors.HexColor("#059669") if payment.status == "paid" else colors.HexColor("#2563EB"))
    pdf.roundRect(width - 62 * mm, height - 24 * mm, 42 * mm, 10 * mm, 3 * mm, fill=True, stroke=False)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawCentredString(width - 41 * mm, height - 20.5 * mm, payment.status.upper())

    y = height - 48 * mm
    pdf.setFillColor(colors.HexColor("#0F172A"))
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(20 * mm, y, "Transaction Summary")
    y -= 8 * mm

    paid_ts = payment.paid_at or payment.updated_at
    paid_ist = paid_ts.astimezone(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
    paid_utc = paid_ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    rows = [
        ("Receipt / Payment ID", str(payment.id)),
        ("Provider Reference", payment.provider_reference),
        ("Provider Link ID", payment.provider_link_id or "-"),
        ("Provider Payment ID", payment.provider_payment_id or "-"),
        ("Payment Provider", payment.provider.upper()),
        ("Merchant / Account Holder", owner.business_name or owner.full_name),
        ("Account Email", owner.email),
        ("Payer Name", payment.customer_name or "-"),
        ("Description", payment.description),
        ("Gross Amount", _format_inr(payment.amount_paise)),
        ("Refunded Amount", _format_inr(payment.refunded_paise)),
        ("Net Settled Amount", _format_inr(payment.amount_paise - payment.refunded_paise)),
        ("Timestamp (IST)", paid_ist),
        ("Timestamp (UTC)", paid_utc),
    ]

    pdf.setFont("Helvetica", 10)
    for label, value in rows:
        pdf.setFillColor(colors.HexColor("#475569"))
        pdf.drawString(20 * mm, y, label)
        pdf.setFillColor(colors.HexColor("#0F172A"))
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(75 * mm, y, str(value)[:72])
        pdf.setFont("Helvetica", 10)
        pdf.setStrokeColor(colors.HexColor("#E2E8F0"))
        pdf.line(20 * mm, y - 2.5 * mm, width - 20 * mm, y - 2.5 * mm)
        y -= 8 * mm

    y -= 6 * mm
    pdf.setFillColor(colors.HexColor("#64748B"))
    pdf.setFont("Helvetica", 8.5)
    pdf.drawString(
        20 * mm,
        y,
        "Security Notice: Payment status is verified strictly via provider-signed webhooks or authenticated server reconciliation.",
    )
    pdf.drawString(
        20 * mm,
        y - 4.5 * mm,
        "This platform never collects or stores UPI PINs, OTPs, bank passwords, or card credentials.",
    )

    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()
