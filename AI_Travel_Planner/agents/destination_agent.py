"""Destination research and activity suggestions."""

from __future__ import annotations

from typing import Any

from agents.common import append_agent_log, llm_is_configured, request_data
from orchestrator.state import (
    AttractionItem,
    DestinationRecommendation,
    TravelPlannerState,
)
from security.prompt_guard import project_agent_context, project_agent_state
from services.travel_service import invoke_structured_agent


_DEMO_ATTRACTIONS: dict[str, list[dict[str, Any]]] = {
    "jaipur": [
        ("Amber Fort", "Historic site", "Hilltop fort complex; allow time for the ramparts.", 3.0, 100),
        ("Hawa Mahal", "Architecture", "Iconic pink sandstone facade in the old city.", 1.5, 50),
        ("City Palace", "Museum", "Palace courtyards, galleries, and royal collections.", 2.5, 200),
        ("Jantar Mantar", "Heritage", "Historic astronomical instruments near the palace.", 1.5, 50),
        ("Johari Bazaar", "Market", "Browse traditional crafts and local street food.", 2.0, 0),
    ],
    "goa": [
        ("Fontainhas", "Culture", "Walk the colorful Latin Quarter lanes in Panaji.", 2.0, 0),
        ("Old Goa Churches", "Heritage", "Explore the historic church complex and museums.", 2.0, 0),
        ("Dona Paula", "Coastal viewpoint", "A relaxed coastal stop with views over the bay.", 1.5, 0),
        ("Miramar Beach", "Beach", "An easy beach walk near Panaji.", 2.0, 0),
        ("Local spice plantation", "Nature", "Choose a locally operated plantation visit.", 3.0, 500),
    ],
    "manali": [
        ("Hadimba Devi Temple", "Heritage", "Forest-surrounded temple in Manali.", 1.5, 0),
        ("Old Manali", "Neighborhood", "Explore cafes, local shops, and riverside paths.", 2.0, 0),
        ("Vashisht", "Village", "Visit the village and its public temple area.", 2.0, 0),
        ("Solang Valley", "Outdoors", "Mountain scenery; activity charges vary by operator.", 4.0, 300),
        ("Manu Temple", "Heritage", "A hillside temple visit with a short local walk.", 1.5, 0),
    ],
    "delhi": [
        ("Humayun's Tomb", "Heritage", "Mughal-era garden tomb and surrounding grounds.", 2.5, 40),
        ("Qutub Minar", "Heritage", "Explore the minaret and archaeological complex.", 2.0, 40),
        ("India Gate", "Landmark", "Visit the central ceremonial boulevard and lawns.", 1.5, 0),
        ("National Museum", "Museum", "A large collection spanning Indian history and art.", 2.5, 20),
        ("Chandni Chowk", "Market", "Explore the old-city lanes and food stalls.", 2.0, 0),
    ],
    "kerala": [
        ("Fort Kochi", "Heritage", "Walk the waterfront streets and historic quarter.", 2.5, 0),
        ("Mattancherry Palace", "Museum", "Visit the palace museum and nearby lanes.", 1.5, 20),
        ("Alleppey backwaters", "Nature", "Compare licensed boat operators before booking.", 4.0, 1000),
        ("Munnar tea gardens", "Nature", "Enjoy mountain scenery and tea-growing landscapes.", 3.0, 0),
        ("Local spice market", "Market", "Browse regional spices and food specialties.", 1.5, 0),
    ],
}


def _demo_recommendation(request: dict[str, Any]) -> DestinationRecommendation:
    destination = str(request["destination_preference"]).strip()
    seed = _DEMO_ATTRACTIONS.get(destination.lower())
    if seed:
        attractions = [
            AttractionItem(
                name=name,
                category=category,
                description=description,
                estimated_visit_hours=hours,
                estimated_entry_fee_inr=fee,
                best_time_of_day=("Morning" if index % 2 == 0 else "Afternoon"),
            )
            for index, (name, category, description, hours, fee) in enumerate(seed)
        ]
        region = "India"
        note = "Local distances and transfer times depend on the exact starting point."
        tips = [
            "Confirm opening hours, entry rules, and local transport before departure.",
            "Carry water and allow extra time for traffic and queues.",
        ]
    else:
        attractions = [
            AttractionItem(
                name=f"Historic or cultural landmark in {destination} (verify locally)",
                category="Culture",
                description="Illustrative demo suggestion; confirm the specific venue locally.",
                estimated_visit_hours=2.0,
            ),
            AttractionItem(
                name=f"Local food market in {destination} (verify locally)",
                category="Food",
                description="Illustrative demo suggestion; check current location and hours.",
                estimated_visit_hours=1.5,
            ),
            AttractionItem(
                name=f"Public park or scenic area in {destination} (verify locally)",
                category="Outdoors",
                description="Illustrative demo suggestion; select a safe, accessible site.",
                estimated_visit_hours=2.0,
            ),
        ]
        region = ""
        note = "Demo mode has no verified route data; check the journey and local travel times."
        tips = [
            "Demo suggestions for custom destinations are illustrative, not verified venue listings.",
            "Check local advisories, opening hours, and accessibility before travel.",
        ]

    return DestinationRecommendation(
        primary_destination=destination,
        region_or_country=region,
        summary=f"A flexible {request.get('travel_type', 'leisure').lower()} break in {destination}.",
        climate_and_best_time="Check seasonal conditions and local advisories for your dates.",
        distance_note=note,
        why_it_fits=(
            "The plan can be tailored to your travel style and stated interests: "
            + ", ".join(request.get("travel_preferences", []) or ["a balanced mix of activities"])
            + "."
        ),
        attractions=attractions,
        recommended_activities=[
            "Explore a local neighborhood at a relaxed pace.",
            "Try regional food at well-reviewed local businesses.",
            "Leave a flexible block for weather and unplanned discoveries.",
        ],
        alternative_destinations=[],
        travel_tips=tips,
    )


def run_destination_agent(state: TravelPlannerState) -> dict[str, Any]:
    state = project_agent_state("destination", state)
    request = request_data(state)
    if llm_is_configured():
        context = project_agent_context(
            "destination",
            {
                "destination_preference": request["destination_preference"],
                "starting_location": request["starting_location"],
                "travel_type": request["travel_type"],
                "duration_days": request["duration_days"],
                "travel_preferences": request["travel_preferences"],
                "travel_month": str(request.get("start_date") or "")[:7],
            },
        )
        result = invoke_structured_agent(
            "You are a careful travel destination specialist. Return valid JSON only, "
            "follow the supplied schema, and do not claim live opening hours, ticket prices, "
            "or travel availability. Label uncertain venue information clearly.",
            context,
            DestinationRecommendation,
            agent_name="destination",
        )
        mode = "llm"
        detail = "Destination suggestions generated with the configured LangChain model."
    else:
        result = _demo_recommendation(request)
        mode = "demo"
        detail = "Offline illustrative destination suggestions; verify local details."

    data = result.model_dump(mode="json")
    return {
        "destination_data": data,
        "agent_logs": append_agent_log(state, "Destination Agent", "complete", detail, mode),
    }
