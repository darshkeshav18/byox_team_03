"""Multi-page dark-theme Personal Wealth Audit PDF generator (ReportLab)."""

from datetime import date, datetime, timezone
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from backend.services.budget_503020 import (
    compute_monthly_audit,
    js_round,
)

BG_DARK = colors.HexColor("#05070f")
HEADER_FILL = colors.HexColor("#0f172a")
ALT_ROW_FILL = colors.HexColor("#090d16")
TEXT_PRIMARY = colors.HexColor("#ffffff")
TEXT_SECONDARY = colors.HexColor("#94a3b8")
ACCENT_BLUE = colors.HexColor("#3b82f6")
BORDER_DARK = colors.HexColor("#1e293b")
STATUS_GREEN = colors.HexColor("#a3e635")
STATUS_ORANGE = colors.HexColor("#f97316")
STATUS_RED = colors.HexColor("#ef4444")
CREDIT_GREEN = colors.HexColor("#10b981")
DEBIT_OFFWHITE = colors.HexColor("#f3f4f6")
DEBIT_ROSE = colors.HexColor("#f43f5e")


def format_indian_number(value: float) -> str:
    """Format numbers with Indian digit grouping (e.g. 1,25,000) matching JS en-IN."""
    num = float(value)
    sign = "-" if num < 0 else ""
    abs_num = abs(num)

    if abs_num % 1 == 0:
        int_str = str(int(abs_num))
        dec_part = ""
    else:
        rounded = f"{abs_num:.2f}".rstrip("0").rstrip(".")
        if "." in rounded:
            int_str, dec = rounded.split(".", 1)
            dec_part = f".{dec}"
        else:
            int_str = rounded
            dec_part = ""

    if len(int_str) <= 3:
        return f"{sign}{int_str}{dec_part}"

    last_three = int_str[-3:]
    rest = int_str[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    grouped_rest = ",".join(reversed(groups))
    return f"{sign}{grouped_rest},{last_three}{dec_part}"


def _format_pdf_timestamp(exp: dict[str, Any]) -> str:
    ts = exp.get("timestamp")
    dt: datetime | None = None
    if ts is not None:
        try:
            dt = datetime.fromtimestamp(float(ts) / 1000.0, tz=timezone.utc)
        except (ValueError, OSError):
            dt = None
    if dt is None and exp.get("date"):
        try:
            d = date.fromisoformat(str(exp["date"])[:10])
            dt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        except ValueError:
            dt = None
    if dt is None:
        return "-"
    return dt.strftime("%d-%b-%Y %I:%M %p")


def _sort_key_ms(exp: dict[str, Any]) -> float:
    ts = exp.get("timestamp")
    if ts is not None:
        try:
            return float(ts)
        except (ValueError, TypeError):
            pass
    d_str = exp.get("date")
    if d_str:
        try:
            d = date.fromisoformat(str(d_str)[:10])
            return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000.0
        except ValueError:
            pass
    return 0.0


def _wrap_text(text: str, max_chars: int = 88) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for w in words[1:]:
        if len(current) + 1 + len(w) <= max_chars:
            current += " " + w
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def generate_audit_pdf(
    *,
    username: str,
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> bytes:
    """Render the dark-themed multi-page MoneyWise Personal Audit PDF using ReportLab."""
    ref = reference_date or datetime.now(timezone.utc).date()
    audit = compute_monthly_audit(profile, expenses, reference_date=ref)

    income = audit["effectiveIncome"]
    total_spent = audit["totalSpent"]
    total_saved = audit["totalSaved"]
    score = audit["score"]
    status_label = audit["status"]
    rec_msg = audit["recommendation"]

    if status_label == "NON-COMPLIANT":
        badge_color = STATUS_RED
    elif status_label == "WARNING":
        badge_color = STATUS_ORANGE
    else:
        badge_color = STATUS_GREEN

    buf = BytesIO()
    page_w, page_h = letter
    c = canvas.Canvas(buf, pagesize=letter)

    def y_pos(top_offset: float) -> float:
        return page_h - top_offset

    def draw_dark_background() -> None:
        c.setFillColor(BG_DARK)
        c.rect(0, 0, page_w, page_h, stroke=0, fill=1)

    # ==================== PAGE 1: SUMMARY & ALLOCATIONS ====================
    draw_dark_background()

    c.setFillColor(ACCENT_BLUE)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(50, y_pos(66), "MoneyWise Personal Financial Statement")

    c.setFillColor(TEXT_SECONDARY)
    c.setFont("Helvetica", 10)
    c.drawString(50, y_pos(85), f"Audit Period: {audit['auditPeriod']}")
    c.drawString(50, y_pos(100), f"Audited User: {username.upper()}")

    # Compliance badge top-right
    c.setFillColor(badge_color)
    c.rect(page_w - 180, y_pos(80), 130, 30, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(page_w - 115, y_pos(69), status_label)

    # Divider
    c.setStrokeColor(BORDER_DARK)
    c.line(50, y_pos(115), page_w - 50, y_pos(115))

    # Financial Metrics Summary Box
    c.setFillColor(TEXT_PRIMARY)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y_pos(145), "Financial Summary")
    c.setStrokeColor(BORDER_DARK)
    c.rect(50, y_pos(225), page_w - 100, 70, stroke=1, fill=0)

    col_w = (page_w - 100) / 3.0
    summary_cols = [
        ("MONTHLY INCOME", f"INR {format_indian_number(income)}"),
        ("TOTAL SPENT", f"INR {format_indian_number(total_spent)}"),
        ("TOTAL SAVED", f"INR {format_indian_number(total_saved)}"),
    ]
    for idx, (lbl, val) in enumerate(summary_cols):
        x = 65 + idx * col_w
        c.setFillColor(TEXT_SECONDARY)
        c.setFont("Helvetica", 9)
        c.drawString(x, y_pos(178), lbl)
        c.setFillColor(TEXT_PRIMARY)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(x, y_pos(200), val)

    # Divider
    c.setStrokeColor(BORDER_DARK)
    c.line(50, y_pos(245), page_w - 50, y_pos(245))

    # Budget Allocations Performance Table
    c.setFillColor(TEXT_PRIMARY)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y_pos(275), "Budget Allocations Performance")

    table_top = 295
    row_h = 25
    c.setFillColor(HEADER_FILL)
    c.rect(50, y_pos(table_top + row_h), page_w - 100, row_h, stroke=0, fill=1)
    c.setFillColor(TEXT_PRIMARY)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(60, y_pos(table_top + 16), "BUDGET CATEGORY")
    c.drawString(195, y_pos(table_top + 16), "TARGET SPLIT")
    c.drawString(285, y_pos(table_top + 16), "TARGET BUDGET")
    c.drawString(390, y_pos(table_top + 16), "ACTUAL SPENT")
    c.drawString(485, y_pos(table_top + 16), "VARIANCE STATUS")

    for idx, row in enumerate(audit["rows"]):
        row_top = table_top + row_h + idx * row_h
        if idx % 2 == 1:
            c.setFillColor(ALT_ROW_FILL)
            c.rect(50, y_pos(row_top + row_h), page_w - 100, row_h, stroke=0, fill=1)

        c.setFillColor(TEXT_PRIMARY)
        c.setFont("Helvetica", 9)
        c.drawString(60, y_pos(row_top + 16), row["bucket"])
        c.drawString(195, y_pos(row_top + 16), f"{row['targetSplit']}%")
        c.drawString(285, y_pos(row_top + 16), f"INR {format_indian_number(js_round(row['targetBudget']))}")
        c.drawString(390, y_pos(row_top + 16), f"INR {format_indian_number(row['actualSpent'])}")

        variance = row["variance"]
        if row["varianceType"] == "over":
            var_text = f"+INR {format_indian_number(js_round(variance))} Over"
            var_color = STATUS_RED
        elif row["varianceType"] == "short":
            var_text = f"-INR {format_indian_number(js_round(abs(variance)))} Short"
            var_color = STATUS_ORANGE
        elif row["varianceType"] == "saved":
            var_text = f"-INR {format_indian_number(js_round(abs(variance)))} Saved"
            var_color = STATUS_GREEN
        else:
            var_text = "On Target"
            var_color = STATUS_GREEN

        c.setFillColor(var_color)
        c.drawString(485, y_pos(row_top + 16), var_text)

    # Divider
    c.setStrokeColor(BORDER_DARK)
    c.line(50, y_pos(400), page_w - 50, y_pos(400))

    # Strategic Compliance Advisory
    c.setFillColor(TEXT_PRIMARY)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y_pos(430), "Strategic Compliance Advisory")

    c.setFillColor(ACCENT_BLUE)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y_pos(455), f"Compliance Score: {score}/100")

    c.setFillColor(TEXT_SECONDARY)
    c.setFont("Helvetica", 10)
    adv_y = 476
    for line in _wrap_text(rec_msg, max_chars=88):
        c.drawString(50, y_pos(adv_y), line)
        adv_y += 14

    c.setFillColor(TEXT_SECONDARY)
    c.setFont("Helvetica", 8)
    c.drawCentredString(page_w / 2.0, 42, "MoneyWise Wealth Advisor Platform • Page 1 of Summary")

    # ==================== PAGE 2+: TRANSACTION LEDGER (PASSBOOK VIEW) ====================
    c.showPage()
    draw_dark_background()

    def draw_ledger_header(top_y: int, continued: bool = False) -> int:
        c.setFillColor(ACCENT_BLUE)
        c.setFont("Helvetica-Bold", 16 if not continued else 14)
        title = "Transaction Ledger (Passbook View) - Continued" if continued else "Transaction Ledger (Passbook View)"
        c.drawString(50, y_pos(top_y), title)

        if not continued:
            c.setFillColor(TEXT_SECONDARY)
            c.setFont("Helvetica", 9)
            c.drawString(50, y_pos(top_y + 18), "Complete list of income and expenditures with category & timestamp details.")
            div_y = top_y + 32
            tbl_y = top_y + 48
        else:
            div_y = top_y + 18
            tbl_y = top_y + 34

        c.setStrokeColor(BORDER_DARK)
        c.line(50, y_pos(div_y), page_w - 50, y_pos(div_y))

        c.setFillColor(HEADER_FILL)
        c.rect(50, y_pos(tbl_y + 20), page_w - 100, 20, stroke=0, fill=1)
        c.setFillColor(TEXT_PRIMARY)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(58, y_pos(tbl_y + 13), "DATE & TIME")
        c.drawString(175, y_pos(tbl_y + 13), "DESCRIPTION / NOTE")
        c.drawString(348, y_pos(tbl_y + 13), "CATEGORY")
        c.drawString(450, y_pos(tbl_y + 13), "AMOUNT")
        c.drawString(525, y_pos(tbl_y + 13), "TYPE")
        return tbl_y + 20

    current_top = draw_ledger_header(60, continued=False)
    row_height = 22
    page_limit_top = 720

    sorted_ledger = sorted(expenses, key=_sort_key_ms, reverse=True)

    for idx, exp in enumerate(sorted_ledger):
        if current_top + row_height > page_limit_top:
            c.setFillColor(TEXT_SECONDARY)
            c.setFont("Helvetica", 8)
            c.drawCentredString(page_w / 2.0, 42, "MoneyWise Wealth Advisor Platform • Secured PDF Document")
            c.showPage()
            draw_dark_background()
            current_top = draw_ledger_header(60, continued=True)

        if idx % 2 == 1:
            c.setFillColor(ALT_ROW_FILL)
            c.rect(50, y_pos(current_top + row_height), page_w - 100, row_height, stroke=0, fill=1)

        is_transfer = exp.get("kind") == "transfer" or exp.get("bucket") == "Transfer"
        is_credit = exp.get("type") == "credit"
        if is_transfer:
            amt_sign = "~"
            amt_color = TEXT_SECONDARY
            type_str = "TRANSFER"
            type_color = ACCENT_BLUE
        else:
            amt_sign = "+" if is_credit else "-"
            amt_color = CREDIT_GREEN if is_credit else DEBIT_OFFWHITE
            type_str = "CREDIT" if is_credit else "DEBIT"
            type_color = CREDIT_GREEN if is_credit else DEBIT_ROSE

        c.setFillColor(TEXT_PRIMARY)
        c.setFont("Helvetica", 8)
        c.drawString(58, y_pos(current_top + 14), _format_pdf_timestamp(exp))

        raw_note = str(exp.get("note") or "").strip()
        if not raw_note:
            raw_note = "Credit received" if is_credit else f"{exp.get('bucket', 'Budget')} transaction"
        cropped_note = raw_note[:30] + "..." if len(raw_note) > 32 else raw_note
        c.drawString(175, y_pos(current_top + 14), cropped_note)

        raw_cat = str(exp.get("category") or "-")
        cropped_cat = raw_cat[:18] + "..." if len(raw_cat) > 20 else raw_cat
        c.drawString(348, y_pos(current_top + 14), cropped_cat)

        amt_val = float(exp.get("amount") or 0)
        c.setFillColor(amt_color)
        c.drawString(450, y_pos(current_top + 14), f"{amt_sign}INR {format_indian_number(amt_val)}")

        c.setFillColor(type_color)
        c.drawString(525, y_pos(current_top + 14), type_str)

        current_top += row_height

    c.setFillColor(TEXT_SECONDARY)
    c.setFont("Helvetica", 8)
    c.drawCentredString(page_w / 2.0, 42, "MoneyWise Wealth Advisor Platform • Secured PDF Document")

    c.save()
    return buf.getvalue()
