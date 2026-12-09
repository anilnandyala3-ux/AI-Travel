"""ReportLab PDF generator for downloadable AI Travel Planner reports."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)


BRAND_NAVY = colors.HexColor("#0F2942")
BRAND_TEAL = colors.HexColor("#0E7490")
BRAND_AMBER = colors.HexColor("#D97706")
SLATE_TEXT = colors.HexColor("#1E293B")
MUTED_TEXT = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BORDER_GRAY = colors.HexColor("#CBD5E1")
SOFT_TEAL_BG = colors.HexColor("#ECFEFF")


def _safe_text(value: Any, fallback: str = "N/A") -> str:
    """Escape XML special characters for ReportLab Paragraph rendering."""
    text = str(value).strip() if value is not None else ""
    if not text:
        text = fallback
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _format_inr(amount: Any) -> str:
    """Format numeric INR values cleanly for PDF tables."""
    try:
        val = float(amount)
        return f"INR {val:,.0f}"
    except (TypeError, ValueError):
        return "INR 0"


def generate_travel_plan_pdf(plan: dict[str, Any]) -> bytes:
    """Build a polished multi-section PDF travel report and return raw PDF bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.6 * cm,
        leftMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title="AI Travel Planner Report",
        author="VoyageAI Multi-Agent Travel Planner",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=BRAND_NAVY,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=MUTED_TEXT,
        spaceAfter=12,
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=BRAND_TEAL,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyCopy",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=SLATE_TEXT,
        spaceAfter=5,
    )
    small_note_style = ParagraphStyle(
        "SmallNote",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        leading=12,
        textColor=MUTED_TEXT,
        spaceAfter=6,
    )

    req = plan.get("request", {})
    dest = plan.get("destination", {})
    budget = plan.get("budget", {})
    itinerary = plan.get("itinerary", {})
    breakdown = budget.get("breakdown", {})

    resolved_dest = dest.get("primary_destination") or req.get("destination_preference", "Custom Destination")
    created_raw = plan.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M")

    story: list[Any] = []

    # Header
    story.append(Paragraph(f"VoyageAI Travel Plan: {_safe_text(resolved_dest)}", title_style))
    story.append(
        Paragraph(
            f"Generated on {_safe_text(str(created_raw)[:19])} | "
            f"From {_safe_text(req.get('starting_location'))} | "
            f"{_safe_text(req.get('travel_type'))} Trip",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=BRAND_TEAL, spaceAfter=10))

    # 1. Travel Overview Table
    story.append(Paragraph("1. Travel Overview", section_style))
    overview_data = [
        ["Starting Location", _safe_text(req.get("starting_location")), "Destination", _safe_text(resolved_dest)],
        ["Duration", f"{req.get('duration_days', 1)} Days", "Travelers", str(req.get("travelers", 1))],
        ["Travel Style", _safe_text(req.get("travel_type")), "Transport Pref.", _safe_text(req.get("preferred_transport"))],
        ["Stay Tier", _safe_text(req.get("accommodation_preference")), "Target Budget", _format_inr(req.get("budget_inr", 0))],
        ["Total Estimated Cost", _format_inr(budget.get("total_estimated_cost_inr", 0)), "Budget Status", _safe_text(budget.get("budget_status_label"))],
    ]
    overview_table = Table(overview_data, colWidths=[3.4 * cm, 5.4 * cm, 3.4 * cm, 5.4 * cm])
    overview_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 0), (-1, -1), SLATE_TEXT),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(overview_table)
    story.append(Spacer(1, 6))

    # 2. Destination Details
    story.append(Paragraph("2. Destination Details &amp; Highlights", section_style))
    story.append(Paragraph(_safe_text(dest.get("summary")), body_style))
    story.append(
        Paragraph(
            f"<b>Best Time &amp; Climate:</b> {_safe_text(dest.get('climate_and_best_time'))}",
            body_style,
        )
    )
    story.append(
        Paragraph(
            f"<b>Distance &amp; Connectivity:</b> {_safe_text(dest.get('distance_note'))}",
            body_style,
        )
    )

    # 3. Recommended Attractions
    attractions = dest.get("attractions", [])
    if attractions:
        story.append(Paragraph("3. Recommended Attractions", section_style))
        attr_rows = [["Attraction", "Category", "Visit Time", "Est. Entry (INR)", "Description"]]
        for item in attractions[:8]:
            attr_rows.append(
                [
                    Paragraph(_safe_text(item.get("name")), body_style),
                    Paragraph(_safe_text(item.get("category")), body_style),
                    Paragraph(f"{item.get('estimated_visit_hours', 2)} hrs", body_style),
                    Paragraph(_format_inr(item.get("estimated_entry_fee_inr", 0)), body_style),
                    Paragraph(_safe_text(item.get("description")), body_style),
                ]
            )
        attr_table = Table(attr_rows, colWidths=[3.4 * cm, 2.3 * cm, 2.0 * cm, 2.5 * cm, 7.4 * cm])
        attr_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), BRAND_NAVY),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(attr_table)

    # 4. Budget Breakdown
    story.append(Paragraph("4. Estimated Budget Breakdown (INR)", section_style))
    disclaimer = budget.get(
        "is_estimate_disclaimer",
        "All costs are planning estimates in INR and not verified live prices or confirmed availability.",
    )
    story.append(Paragraph(_safe_text(disclaimer), small_note_style))

    budget_rows = [
        ["Expense Category", "Estimated Amount", "Notes"],
        ["Transportation", _format_inr(breakdown.get("transportation_inr", 0)), f"Preferred: {_safe_text(req.get('preferred_transport'))}"],
        ["Accommodation", _format_inr(breakdown.get("accommodation_inr", 0)), f"Tier: {_safe_text(req.get('accommodation_preference'))}"],
        ["Food & Dining", _format_inr(breakdown.get("food_inr", 0)), f"For {req.get('travelers', 1)} traveler(s), {req.get('duration_days', 1)} day(s)"],
        ["Sightseeing & Activities", _format_inr(breakdown.get("activities_inr", 0)), "Entry fees & local experiences (est.)"],
        ["Other / Buffer Expenses", _format_inr(breakdown.get("other_inr", 0)), "Local transit & contingency"],
        ["Total Estimated Cost", _format_inr(budget.get("total_estimated_cost_inr", 0)), _safe_text(budget.get("budget_status_label"))],
        ["User Target Budget", _format_inr(budget.get("user_budget_inr", req.get("budget_inr", 0))), f"Remaining: {_format_inr(budget.get('remaining_budget_inr', 0))}"],
    ]
    budget_table = Table(budget_rows, colWidths=[5.2 * cm, 4.0 * cm, 8.4 * cm])
    budget_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, -2), (-1, -1), SOFT_TEAL_BG),
                ("FONTNAME", (0, -2), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(budget_table)

    alternatives = budget.get("money_saving_alternatives", [])
    if alternatives:
        story.append(Spacer(1, 5))
        story.append(Paragraph("<b>Budget Optimization &amp; Cheaper Alternatives:</b>", body_style))
        for alt in alternatives[:5]:
            story.append(Paragraph(f"&bull; {_safe_text(alt)}", body_style))

    # 5. Day-wise Itinerary
    story.append(Paragraph("5. Day-wise Travel Itinerary", section_style))
    if itinerary.get("overview"):
        story.append(Paragraph(_safe_text(itinerary.get("overview")), body_style))

    for day in itinerary.get("days", []):
        day_num = day.get("day_number", "?")
        theme = day.get("theme", "Exploration")
        story.append(
            Paragraph(
                f"<b>Day {day_num}: {_safe_text(theme)}</b> (Est. Day Cost: {_format_inr(day.get('day_estimated_cost_inr', 0))})",
                ParagraphStyle(
                    "DayHeading",
                    parent=body_style,
                    fontName="Helvetica-Bold",
                    fontSize=10.5,
                    textColor=BRAND_NAVY,
                    spaceBefore=8,
                    spaceAfter=3,
                ),
            )
        )
        day_rows = [["Time", "Schedule", "Activity & Location", "Est. Cost"]]
        for slot_key in ("morning", "afternoon", "evening"):
            slot = day.get(slot_key) or {}
            title = _safe_text(slot.get("title"), "Flexible Exploration")
            loc = _safe_text(slot.get("location_name"), resolved_dest)
            desc = _safe_text(slot.get("description"), "")
            window = _safe_text(slot.get("time_window"), slot_key.title())
            hrs = slot.get("duration_hours", 2)
            day_rows.append(
                [
                    Paragraph(f"<b>{slot_key.title()}</b>", body_style),
                    Paragraph(f"{window}<br/>({hrs} hrs)", body_style),
                    Paragraph(f"<b>{title}</b> — {loc}<br/>{desc}", body_style),
                    Paragraph(_format_inr(slot.get("estimated_cost_inr", 0)), body_style),
                ]
            )
        day_table = Table(day_rows, colWidths=[2.3 * cm, 2.8 * cm, 10.1 * cm, 2.4 * cm])
        day_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), BRAND_TEAL),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(day_table)
        meals = day.get("meal_suggestions", [])
        if meals:
            story.append(
                Paragraph(
                    f"<i>Suggested Meals:</i> {_safe_text(', '.join(str(m) for m in meals))}",
                    small_note_style,
                )
            )

    # 6. Travel Tips
    tips = list(dict.fromkeys((dest.get("travel_tips") or []) + (itinerary.get("packing_and_logistics_tips") or [])))
    if tips:
        story.append(Paragraph("6. Important Travel Tips &amp; Logistics", section_style))
        for tip in tips[:8]:
            story.append(Paragraph(f"&bull; {_safe_text(tip)}", body_style))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
