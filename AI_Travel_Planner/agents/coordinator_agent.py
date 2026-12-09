"""Coordinator review, validation, and final plan assembly."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agents.common import append_agent_log, request_data
from orchestrator.state import TravelPlannerState
from security.prompt_guard import project_agent_state
from utils.budget_calculator import compute_budget_totals


def run_coordinator_agent(state: TravelPlannerState) -> dict[str, Any]:
    state = project_agent_state("coordinator", state)
    request = request_data(state)
    required = ("destination_data", "hotel_data", "budget_data", "itinerary_data")
    missing = [key for key in required if not state.get(key)]
    if missing:
        raise ValueError(f"Coordinator cannot assemble a plan; missing agent results: {missing}.")

    itinerary = state["itinerary_data"]
    expected_days = int(request["duration_days"])
    days = itinerary.get("days", [])
    if len(days) != expected_days:
        raise ValueError(
            f"Itinerary Agent returned {len(days)} day(s); exactly {expected_days} are required."
        )

    budget_data = state["budget_data"]
    reconciled = compute_budget_totals(
        budget_data.get("breakdown", {}),
        float(request["budget_inr"]),
    )
    budget_data = {**budget_data, **reconciled}
    checks = {
        "all_four_agents_completed": True,
        "itinerary_day_count_matches_request": len(days) == expected_days,
        "budget_total_recomputed": True,
        "budget_within_limit": reconciled["within_budget"],
        "hotel_prices_are_estimates": True,
        "hotel_availability_claimed": False,
    }

    notes = [
        "The Budget Agent total was recomputed from the expense categories before delivery.",
        "Hotel listing details and estimated accommodation costs are presented separately.",
        "No hotel availability or booking price is represented as verified.",
    ]
    if not reconciled["within_budget"]:
        notes.append(
            "The selected plan exceeds budget; cost-saving alternatives are shown rather than "
            "silently changing the requested travel style."
        )

    log = append_agent_log(
        state,
        "Coordinator Agent",
        "complete",
        "Reconciled the four specialist outputs, checked itinerary duration, and verified budget math.",
        "rules",
    )
    logs = list(state.get("agent_logs", []))
    logs.append(log[-1])

    final_plan: dict[str, Any] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request": request,
        "destination": state["destination_data"],
        "hotels": state["hotel_data"],
        "budget": budget_data,
        "itinerary": itinerary,
        "map_data": {
            "status": "not_requested",
            "markers": [],
            "route": None,
            "unresolved_locations": [],
        },
        "agent_logs": logs,
        "coordinator": {
            "checks": checks,
            "notes": notes,
            "budget_compatible": reconciled["within_budget"],
        },
        "mode": state.get("mode", "demo"),
    }
    return {
        "validation": checks,
        "agent_logs": logs,
        "final_plan": final_plan,
    }
