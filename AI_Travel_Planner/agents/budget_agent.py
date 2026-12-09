"""Deterministic expense estimation and budget verification."""

from __future__ import annotations

from typing import Any

from agents.common import append_agent_log, request_data
from orchestrator.state import TravelPlannerState
from security.prompt_guard import project_agent_state
from utils.budget_calculator import compute_budget_totals


_TRANSPORT_PER_TRAVELER_INR = {
    "Bus": 1200.0,
    "Train": 2200.0,
    "Flight": 7500.0,
    "Car": 4000.0,
    "Any": 4000.0,
}


def run_budget_agent(state: TravelPlannerState) -> dict[str, Any]:
    state = project_agent_state("budget", state)
    request = request_data(state)
    hotels = state.get("hotel_data")
    if not hotels:
        raise ValueError("Hotel estimates must be available before budget analysis.")

    travelers = int(request["travelers"])
    days = int(request["duration_days"])
    nights = int(hotels["nights_assumed"])
    selected_hotel = next(
        (
            option
            for option in hotels["options"]
            if option["tier"] == request.get("accommodation_preference", "Standard")
        ),
        hotels["options"][1],
    )
    breakdown = {
        "transportation_inr": _TRANSPORT_PER_TRAVELER_INR[
            request.get("preferred_transport", "Any")
        ]
        * travelers,
        "accommodation_inr": float(selected_hotel["estimated_total_inr"]),
        "food_inr": 800.0 * travelers * days,
        "activities_inr": 500.0 * travelers * days,
        "other_inr": 300.0 * travelers * days,
    }
    budget = compute_budget_totals(breakdown, float(request["budget_inr"]))
    within_budget = budget["within_budget"]
    saving_options = [
        "Compare bus or train fares and book flexible travel early.",
        "Choose a lower accommodation tier or a stay with breakfast included.",
        "Mix free public attractions with paid experiences and set a daily food limit.",
    ]
    data: dict[str, Any] = {
        **budget,
        "currency": "INR",
        "is_estimate_disclaimer": (
            "All figures are planning estimates in INR, not live transport fares, "
            "hotel rates, confirmed availability, or guaranteed ticket prices."
        ),
        "cost_assumptions": [
            "Transport uses a broad round-trip per-traveler allowance; actual distance and fares vary.",
            f"Accommodation assumes {hotels['rooms_assumed']} room(s) for {nights} night(s) at the selected tier estimate.",
            "Food, activities, and contingency are per-person daily planning allowances.",
            "Taxes, seasonal surcharges, and individual booking choices may change totals.",
        ],
        "money_saving_alternatives": saving_options,
        "revision_notes": (
            "The current estimate is within the requested budget."
            if within_budget
            else "The current estimate exceeds the requested budget; review lower-cost alternatives."
        ),
    }
    return {
        "budget_data": data,
        "agent_logs": append_agent_log(
            state,
            "Budget Agent",
            "complete",
            f"Recalculated totals from expense categories; {budget['budget_status_label'].lower()}.",
            "rules",
        ),
    }
