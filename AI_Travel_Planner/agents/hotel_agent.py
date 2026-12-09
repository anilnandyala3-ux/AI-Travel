"""Hotel listing retrieval and clearly labeled accommodation estimates."""

from __future__ import annotations

import math
from typing import Any

from agents.common import append_agent_log, request_data
from orchestrator.state import TravelPlannerState
from security.prompt_guard import project_agent_state
from services.hotel_service import search_hotels


_ESTIMATED_NIGHTLY_RATES_INR = {
    "Budget": 2000.0,
    "Standard": 5000.0,
    "Luxury": 12000.0,
}


def run_hotel_agent(state: TravelPlannerState) -> dict[str, Any]:
    state = project_agent_state("hotel", state)
    request = request_data(state)
    nights = max(int(request["duration_days"]) - 1, 0)
    rooms = math.ceil(int(request["travelers"]) / 2)
    destination = str(request["destination_preference"])
    result = search_hotels(destination)

    options: list[dict[str, Any]] = []
    for tier in ("Budget", "Standard", "Luxury"):
        matching = next(
            (hotel for hotel in result["listings"] if hotel.get("tier") == tier),
            None,
        )
        rate = _ESTIMATED_NIGHTLY_RATES_INR[tier]
        options.append(
            {
                "tier": tier,
                "name": matching["name"] if matching else f"{tier} stay in {destination} (demo example)",
                "address": matching.get("address", "Example option only; confirm a property locally.")
                if matching
                else "Example option only; no specific property has been verified.",
                "rating": matching.get("rating") if matching else None,
                "google_maps_uri": matching.get("google_maps_uri") if matching else None,
                "listing_status": "Verified Google Places listing" if matching else "Illustrative demo category",
                "estimated_nightly_rate_inr": rate,
                "estimated_total_inr": round(rate * nights * rooms, 2),
                "rate_label": "Planning estimate only — not a live rate or availability",
                "price_level_signal": matching.get("price_level") if matching else None,
            }
        )

    selected_tier = str(request.get("accommodation_preference", "Standard"))
    selected = next(option for option in options if option["tier"] == selected_tier)
    data = {
        "destination": destination,
        "source": result["source"],
        "retrieved_at": result.get("retrieved_at"),
        "listings_verified": result["source"] == "google_places",
        "availability_checked": False,
        "prices_verified": False,
        "disclaimer": (
            "Google Places verifies business listing details only. It does not provide "
            "confirmed availability or booking rates here. Every rupee amount shown is "
            "a planning estimate, not a live hotel price."
        ),
        "warning": result.get("warning"),
        "rooms_assumed": rooms,
        "nights_assumed": nights,
        "selected_tier": selected_tier,
        "selected_estimated_total_inr": selected["estimated_total_inr"],
        "options": options,
    }
    mode = "live listings + estimates" if data["listings_verified"] else "demo estimates"
    return {
        "hotel_data": data,
        "agent_logs": append_agent_log(
            state,
            "Hotel Agent",
            "complete",
            f"{mode}; no live availability or prices are asserted.",
            mode,
        ),
    }
