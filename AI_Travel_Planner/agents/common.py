"""Shared helpers used by travel-planning agents."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from config import Config
from orchestrator.state import TravelPlannerState


def append_agent_log(
    state: TravelPlannerState,
    agent: str,
    status: str,
    detail: str,
    mode: str = "rules",
) -> list[dict[str, str]]:
    """Return a new log list with an auditable agent result appended."""
    logs = list(state.get("agent_logs", []))
    logs.append(
        {
            "agent": agent,
            "status": status,
            "mode": mode,
            "detail": detail,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    return logs


def llm_is_configured() -> bool:
    """Check configuration without exposing credentials."""
    return Config.get_active_llm_provider() is not None


def request_data(state: TravelPlannerState) -> dict[str, Any]:
    """Return the validated request from shared state."""
    request = state.get("request")
    if not isinstance(request, dict):
        raise ValueError("The travel request is missing from the shared agent state.")
    return request
