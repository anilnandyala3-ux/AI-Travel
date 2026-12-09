"""Day-wise itinerary construction."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from agents.common import append_agent_log, llm_is_configured, request_data
from orchestrator.state import (
    ActivitySlot,
    DayPlan,
    ItineraryPlan,
    TravelPlannerState,
)
from security.prompt_guard import project_agent_context, project_agent_state
from services.travel_service import invoke_structured_agent


_SLOT_TIMES = (
    ("morning", "Morning", "09:00–12:00", "Morning"),
    ("afternoon", "Afternoon", "13:00–16:30", "Afternoon"),
    ("evening", "Evening", "17:30–19:30", "Evening"),
)


def _demo_itinerary(state: TravelPlannerState) -> ItineraryPlan:
    request = request_data(state)
    destination = state["destination_data"]
    attractions = destination["attractions"]
    days: list[DayPlan] = []
    start_date = request.get("start_date")

    for day_number in range(1, int(request["duration_days"]) + 1):
        slots: dict[str, ActivitySlot] = {}
        selected_today: list[dict[str, Any]] = []
        for offset, (slot_key, time_of_day, time_window, best_time) in enumerate(_SLOT_TIMES):
            eligible = [
                attraction
                for attraction in attractions
                if attraction.get("best_time_of_day") == best_time
            ] or attractions
            attraction = eligible[(day_number + offset - 1) % len(eligible)]
            selected_today.append(attraction)
            slots[slot_key] = ActivitySlot(
                time_of_day=time_of_day,
                time_window=time_window,
                title=str(attraction["name"]),
                location_name=str(attraction["name"]),
                description=str(attraction["description"]),
                duration_hours=min(float(attraction.get("estimated_visit_hours", 2)), 3.5),
                estimated_cost_inr=float(attraction.get("estimated_entry_fee_inr", 0)),
                transit_note="Allow time for local transfers; exact routes are not verified.",
            )

        day_date = ""
        if start_date:
            day_date = (date.fromisoformat(str(start_date)) + timedelta(days=day_number - 1)).isoformat()
        names = [item["name"] for item in selected_today]
        days.append(
            DayPlan(
                day_number=day_number,
                theme=f"Day {day_number}: {destination['primary_destination']} exploration",
                morning=slots["morning"],
                afternoon=slots["afternoon"],
                evening=slots["evening"],
                meal_suggestions=[
                    "Choose a well-reviewed local restaurant.",
                    "Keep meal plans flexible around sightseeing and opening times.",
                ],
                day_estimated_cost_inr=sum(slot.estimated_cost_inr for slot in slots.values()),
            )
        )
        if day_date:
            days[-1].theme = f"{day_date} — {', '.join(names[:2])}"

    return ItineraryPlan(
        destination=destination["primary_destination"],
        duration_days=len(days),
        overview=(
            "A paced outline with three activity blocks per day and a midday break. "
            "Check local opening hours and transit before booking."
        ),
        days=days,
        packing_and_logistics_tips=[
            "Keep travel between distant sights flexible; no route times have been verified.",
            "Carry water, weather-appropriate clothing, and copies of essential documents.",
        ],
    )


def run_itinerary_agent(state: TravelPlannerState) -> dict[str, Any]:
    state = project_agent_state("itinerary", state)
    request = request_data(state)
    if llm_is_configured():
        destination = state["destination_data"]
        context = project_agent_context(
            "itinerary",
            {
                "destination": destination["primary_destination"],
                "duration_days": request["duration_days"],
                "travel_type": request["travel_type"],
                "travel_preferences": request["travel_preferences"],
                "start_date": request.get("start_date"),
                "destination_research": destination,
            },
        )
        result = invoke_structured_agent(
            "You are a practical travel itinerary specialist. Return valid JSON only and follow "
            "the supplied schema. Schedule no more than three main activities daily, allow "
            "meal/rest breaks, and never invent verified travel times or opening hours.",
            context,
            ItineraryPlan,
            agent_name="itinerary",
        )
        mode = "llm"
        detail = "Day-wise schedule generated with the configured LangChain model."
    else:
        result = _demo_itinerary(state)
        mode = "demo"
        detail = "Offline itinerary outline with flexible transit and venue checks."

    return {
        "itinerary_data": result.model_dump(mode="json"),
        "agent_logs": append_agent_log(state, "Itinerary Agent", "complete", detail, mode),
    }
