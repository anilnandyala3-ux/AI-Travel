"""LangGraph workflow for the four specialist agents and coordinator."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from agents.budget_agent import run_budget_agent
from agents.coordinator_agent import run_coordinator_agent
from agents.destination_agent import run_destination_agent
from agents.hotel_agent import run_hotel_agent
from agents.itinerary_agent import run_itinerary_agent
from config import Config
from orchestrator.state import TravelPlannerState, TravelRequest


def build_travel_graph():
    """Build the sequential shared-state graph and compile it for execution."""
    graph = StateGraph(TravelPlannerState)
    graph.add_node("destination_agent", run_destination_agent)
    graph.add_node("hotel_agent", run_hotel_agent)
    graph.add_node("budget_agent", run_budget_agent)
    graph.add_node("itinerary_agent", run_itinerary_agent)
    graph.add_node("coordinator_agent", run_coordinator_agent)
    graph.add_edge(START, "destination_agent")
    graph.add_edge("destination_agent", "hotel_agent")
    graph.add_edge("hotel_agent", "budget_agent")
    graph.add_edge("budget_agent", "itinerary_agent")
    graph.add_edge("itinerary_agent", "coordinator_agent")
    graph.add_edge("coordinator_agent", END)
    return graph.compile()


def generate_travel_plan(request: TravelRequest | dict[str, Any]) -> dict[str, Any]:
    """Validate a request, execute all agents, and return the coordinator's plan."""
    validated = request if isinstance(request, TravelRequest) else TravelRequest.model_validate(request)
    state: TravelPlannerState = {
        "request": validated.model_dump(mode="json"),
        "agent_logs": [],
        "mode": "llm" if Config.get_active_llm_provider() else "demo",
    }
    result = build_travel_graph().invoke(state)
    final_plan = result.get("final_plan")
    if not isinstance(final_plan, dict):
        errors = result.get("errors", [])
        raise RuntimeError(f"Travel graph completed without a final plan. {errors}")
    return final_plan
