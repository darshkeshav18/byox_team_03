"""3-slide 16:9 PowerPoint Wealth Audit generator (python-pptx)."""

from datetime import date, datetime, timezone
from io import BytesIO
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from backend.services.budget_503020 import (
    compute_food_delivery_stats,
    compute_monthly_spent,
    compute_monthly_spent_by_category,
    effective_income,
    js_round,
)
from backend.services.reports_pdf import format_indian_number


def _set_slide_background(slide, hex_color: str) -> None:
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor.from_string(hex_color)


def _add_textbox(
    slide,
    *,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    font_size: int,
    color_hex: str,
    bold: bool = False,
) -> None:
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.text = text
    for paragraph in tf.paragraphs:
        paragraph.font.name = "Arial"
        paragraph.font.size = Pt(font_size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = RGBColor.from_string(color_hex)


def generate_audit_pptx(
    *,
    username: str,
    profile: dict[str, Any],
    expenses: list[dict[str, Any]],
    reference_date: date | None = None,
) -> bytes:
    """Render the exact 3-slide MoneyWise Wealth Audit PPTX deck using effective_income."""
    ref = reference_date or datetime.now(timezone.utc).date()
    income = effective_income(float(profile.get("income") or 0), expenses, reference_date=ref)
    splits = profile.get("budgetSplits") or {"needs": 50, "wants": 30, "savings": 20}
    spent = compute_monthly_spent(expenses, reference_date=ref)

    total_spent = spent["Needs"] + spent["Wants"]
    remaining = income - (total_spent + spent["Savings"])

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # ==================== SLIDE 1: WELCOME SLIDE ====================
    slide1 = prs.slides.add_slide(blank_layout)
    _set_slide_background(slide1, "0F172A")

    _add_textbox(
        slide1,
        x=1.0, y=2.0, w=10.5, h=0.8,
        text="MONEYWISE WEALTH AUDIT",
        font_size=36, color_hex="38BDF8", bold=True,
    )
    _add_textbox(
        slide1,
        x=1.0, y=2.8, w=10.5, h=0.5,
        text="Monthly Personal Wealth & Budget Compliance Audit",
        font_size=18, color_hex="94A3B8",
    )
    _add_textbox(
        slide1,
        x=1.0, y=4.5, w=8.5, h=1.0,
        text=f"Audited User: {username.upper()}\nGenerated On: {ref.strftime('%d %B %Y')}",
        font_size=14, color_hex="64748B",
    )

    # ==================== SLIDE 2: ALLOCATION & SPEND PERFORMANCE ====================
    slide2 = prs.slides.add_slide(blank_layout)
    _set_slide_background(slide2, "F8FAFC")

    _add_textbox(
        slide2,
        x=0.5, y=0.4, w=12.0, h=0.6,
        text="BUDGET ALLOCATION PERFORMANCE",
        font_size=24, color_hex="1E293B", bold=True,
    )

    needs_target = js_round(income * (int(splits.get("needs", 50)) / 100.0))
    wants_target = js_round(income * (int(splits.get("wants", 30)) / 100.0))
    savings_target = js_round(income * (int(splits.get("savings", 20)) / 100.0))

    rows_data = [
        ["Budget Split", "Target Limit", "Actual Spent", "Compliance Status"],
        [
            "Needs (50% Standard)",
            f"₹{format_indian_number(needs_target)} ({splits.get('needs', 50)}%)",
            f"₹{format_indian_number(spent['Needs'])}",
            "Over limit (Alert)" if spent["Needs"] > needs_target else "Under limit (Healthy)",
        ],
        [
            "Wants (30% Standard)",
            f"₹{format_indian_number(wants_target)} ({splits.get('wants', 30)}%)",
            f"₹{format_indian_number(spent['Wants'])}",
            "Over limit (Alert)" if spent["Wants"] > wants_target else "Under limit (Healthy)",
        ],
        [
            "Savings (20% Standard)",
            f"₹{format_indian_number(savings_target)} ({splits.get('savings', 20)}%)",
            f"₹{format_indian_number(spent['Savings'])}",
            "Logged & Saved",
        ],
    ]

    table_shape = slide2.shapes.add_table(4, 4, Inches(0.5), Inches(1.2), Inches(7.5), Inches(2.6))
    table = table_shape.table
    col_widths = [Inches(2.0), Inches(1.8), Inches(1.7), Inches(2.0)]
    for idx, cw in enumerate(col_widths):
        table.columns[idx].width = cw

    for r_idx, row_vals in enumerate(rows_data):
        for c_idx, cell_text in enumerate(row_vals):
            cell = table.cell(r_idx, c_idx)
            cell.text = cell_text
            fill = cell.fill
            fill.solid()
            if r_idx == 0:
                fill.fore_color.rgb = RGBColor.from_string("1E293B")
            else:
                fill.fore_color.rgb = RGBColor.from_string("FFFFFF")
            for p in cell.text_frame.paragraphs:
                p.font.name = "Arial"
                p.font.size = Pt(12)
                p.font.bold = r_idx == 0
                p.font.color.rgb = RGBColor.from_string("FFFFFF" if r_idx == 0 else "1E293B")

    _add_textbox(
        slide2,
        x=8.4, y=1.2, w=4.4, h=0.4,
        text="FINANCIAL HEALTH SUMMARY",
        font_size=14, color_hex="0F172A", bold=True,
    )
    summary_text = (
        f"• Total Take-home Income: ₹{format_indian_number(income)}\n\n"
        f"• Total Outflow Spent: ₹{format_indian_number(total_spent)}\n\n"
        f"• Total Saved / Invested: ₹{format_indian_number(spent['Savings'])}\n\n"
        f"• Available Balance left: ₹{format_indian_number(remaining)}"
    )
    _add_textbox(
        slide2,
        x=8.4, y=1.8, w=4.4, h=3.5,
        text=summary_text,
        font_size=12, color_hex="334155",
    )

    # ==================== SLIDE 3: CATEGORY OUTLAYS & RECOMMENDATIONS ====================
    slide3 = prs.slides.add_slide(blank_layout)
    _set_slide_background(slide3, "F8FAFC")

    _add_textbox(
        slide3,
        x=0.5, y=0.4, w=12.0, h=0.6,
        text="SPENDING CATEGORIES & AUDIT ACTION PLAN",
        font_size=24, color_hex="1E293B", bold=True,
    )

    spent_by_cat = compute_monthly_spent_by_category(expenses, reference_date=ref)
    sorted_cats = sorted(spent_by_cat.items(), key=lambda item: item[1], reverse=True)[:3]

    cat_text = "Top Expenditures:\n"
    if sorted_cats:
        for idx, (cat_name, amt) in enumerate(sorted_cats):
            cat_text += f"{idx + 1}. {cat_name}: ₹{format_indian_number(amt)}\n"
    else:
        cat_text += "No transactions logged this month."

    food_stats = compute_food_delivery_stats(expenses, reference_date=ref)
    cat_text += f"\nFood Delivery Aggregate: ₹{format_indian_number(food_stats['total'])} ({food_stats['count']} orders)"

    _add_textbox(
        slide3,
        x=0.5, y=1.4, w=6.0, h=4.0,
        text=cat_text,
        font_size=13, color_hex="334155",
    )

    _add_textbox(
        slide3,
        x=7.0, y=1.4, w=5.8, h=0.4,
        text="AUDIT RECOMMENDATIONS",
        font_size=16, color_hex="0F172A", bold=True,
    )

    rec_lines: list[str] = []
    if spent["Needs"] > needs_target:
        over = js_round(spent["Needs"] - needs_target)
        rec_lines.append(
            f"• Needs are over target by ₹{format_indian_number(over)}. Audit fixed utility bills, rent settings, or EMIs to cut down essential costs."
        )
    if spent["Wants"] > wants_target:
        over = js_round(spent["Wants"] - wants_target)
        rec_lines.append(
            f"• Wants are over target by ₹{format_indian_number(over)}. Pause sub-categories like OTT Subscriptions or Food Delivery ordering."
        )
    if spent["Savings"] < savings_target:
        rec_lines.append(
            f"• Savings are below your set goal of ₹{format_indian_number(savings_target)}. Automate mutual fund SIP injections or equity deposits."
        )

    rec_text = (
        "\n\n".join(rec_lines)
        if rec_lines
        else "🎉 Excellent job! You are perfectly compliant with your target allocations. Continue maintaining this healthy saving discipline to grow your long-term assets!"
    )
    _add_textbox(
        slide3,
        x=7.0, y=2.0, w=5.8, h=3.5,
        text=rec_text,
        font_size=12, color_hex="059669",
    )

    out = BytesIO()
    prs.save(out)
    return out.getvalue()
