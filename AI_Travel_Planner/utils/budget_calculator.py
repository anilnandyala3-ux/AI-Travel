"""Budget math validation and normalization helpers."""

from __future__ import annotations

from typing import Any


def compute_budget_totals(
    breakdown: dict[str, Any],
    user_budget_inr: float,
) -> dict[str, Any]:
    """Recalculate total estimated cost and remaining budget deterministically.

    Prevents LLM arithmetic drift, negative categories, or invalid totals.
    """
    if user_budget_inr <= 0:
        raise ValueError("User budget must be greater than zero INR.")

    categories = (
        "transportation_inr",
        "accommodation_inr",
        "food_inr",
        "activities_inr",
        "other_inr",
    )
    cleaned: dict[str, float] = {}
    for key in categories:
        raw_val = breakdown.get(key, 0.0)
        try:
            num = float(raw_val)
        except (TypeError, ValueError):
            num = 0.0
        cleaned[key] = round(max(0.0, num), 2)

    total_estimated = round(sum(cleaned.values()), 2)
    remaining = round(user_budget_inr - total_estimated, 2)
    within_budget = remaining >= 0

    utilization_pct = round((total_estimated / user_budget_inr) * 100.0, 1)
    if total_estimated <= user_budget_inr * 0.9:
        status_label = "Comfortable Budget"
    elif total_estimated <= user_budget_inr:
        status_label = "Within Budget (Tight)"
    else:
        status_label = "Over Budget"

    percentages = {
        key: round((val / total_estimated) * 100.0, 1) if total_estimated > 0 else 0.0
        for key, val in cleaned.items()
    }

    return {
        "breakdown": cleaned,
        "total_estimated_cost_inr": total_estimated,
        "user_budget_inr": round(float(user_budget_inr), 2),
        "remaining_budget_inr": remaining,
        "within_budget": within_budget,
        "utilization_percent": utilization_pct,
        "budget_status_label": status_label,
        "category_percentages": percentages,
    }


def validate_budget_consistency(budget_data: dict[str, Any], user_budget_inr: float) -> tuple[bool, list[str]]:
    """Validate that a BudgetAnalysis dictionary has sane, consistent numbers."""
    issues: list[str] = []
    breakdown = budget_data.get("breakdown")
    if not isinstance(breakdown, dict):
        return False, ["Missing budget breakdown object."]

    computed = compute_budget_totals(breakdown, user_budget_inr)
    if computed["total_estimated_cost_inr"] <= 0:
        issues.append("Total estimated cost must be greater than zero.")

    if computed["breakdown"]["accommodation_inr"] < 0 or computed["breakdown"]["food_inr"] < 0:
        issues.append("Expense categories cannot be negative.")

    return len(issues) == 0, issues
