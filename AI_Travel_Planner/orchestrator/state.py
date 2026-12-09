"""Shared Pydantic schemas and TypedDict state for the Multi-Agent Travel Planner."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, TypedDict
from pydantic import BaseModel, Field, field_validator, model_validator

from security.prompt_guard import validate_user_text


TravelType = Literal["Adventure", "Family", "Friends", "Romantic", "Religious", "Solo"]
TransportPreference = Literal["Bus", "Train", "Flight", "Car", "Any"]
AccommodationPreference = Literal["Budget", "Standard", "Luxury"]
TravelPreferenceText = Annotated[str, Field(min_length=1, max_length=64)]


class TravelRequest(BaseModel):
    """Validated user input payload for generating a travel plan."""

    starting_location: str = Field(..., min_length=2, max_length=120)
    destination_preference: str = Field(..., min_length=2, max_length=150)
    budget_inr: float = Field(..., gt=0, le=50_000_000)
    duration_days: int = Field(..., ge=1, le=30)
    travelers: int = Field(..., ge=1, le=30)
    start_date: date | None = None
    end_date: date | None = None
    travel_type: TravelType = "Friends"
    preferred_transport: TransportPreference = "Any"
    accommodation_preference: AccommodationPreference = "Standard"
    travel_preferences: list[TravelPreferenceText] = Field(default_factory=list, max_length=10)

    @field_validator("starting_location", "destination_preference")
    @classmethod
    def clean_location(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Location must contain at least 2 characters.")
        return validate_user_text(cleaned, "Location")

    @field_validator("travel_preferences")
    @classmethod
    def clean_preferences(cls, values: list[str]) -> list[str]:
        cleaned = (
            validate_user_text(value, "Travel preference")
            for value in values
            if value.strip()
        )
        return list(dict.fromkeys(cleaned))

    @field_validator("end_date")
    @classmethod
    def validate_date_range(cls, end_date: date | None, info: Any) -> date | None:
        start_date = info.data.get("start_date")
        if start_date and end_date and end_date < start_date:
            raise ValueError("End date must be on or after the start date.")
        return end_date

    @model_validator(mode="after")
    def validate_trip_duration(self) -> TravelRequest:
        if self.start_date and self.end_date:
            calendar_days = (self.end_date - self.start_date).days + 1
            if calendar_days != self.duration_days:
                raise ValueError(
                    "Duration must match the inclusive number of days between the travel dates."
                )
        return self


class AttractionItem(BaseModel):
    """A recommended tourist attraction or sightseeing location."""

    name: str
    category: str = "Sightseeing"
    description: str
    estimated_visit_hours: float = Field(default=2.0, ge=0.5, le=12.0)
    estimated_entry_fee_inr: float = Field(default=0.0, ge=0.0)
    best_time_of_day: str = "Morning"


class DestinationRecommendation(BaseModel):
    """Structured output produced by Agent 1 (Destination Agent)."""

    primary_destination: str
    region_or_country: str
    summary: str
    climate_and_best_time: str
    distance_note: str
    why_it_fits: str
    attractions: list[AttractionItem] = Field(default_factory=list, min_length=3)
    recommended_activities: list[str] = Field(default_factory=list)
    alternative_destinations: list[dict[str, str]] = Field(default_factory=list)
    travel_tips: list[str] = Field(default_factory=list)


class BudgetCategoryBreakdown(BaseModel):
    """Estimated INR expenses by category (explicitly estimates, not live quotes)."""

    transportation_inr: float = Field(..., ge=0)
    accommodation_inr: float = Field(..., ge=0)
    food_inr: float = Field(..., ge=0)
    activities_inr: float = Field(..., ge=0)
    other_inr: float = Field(..., ge=0)


class BudgetAnalysis(BaseModel):
    """Structured output produced by Agent 2 (Budget Agent)."""

    currency: str = "INR"
    is_estimate_disclaimer: str = (
        "All figures are AI-generated planning estimates in INR, not live booking quotes, "
        "confirmed hotel availability, or guaranteed ticket prices."
    )
    breakdown: BudgetCategoryBreakdown
    total_estimated_cost_inr: float = Field(..., ge=0)
    user_budget_inr: float = Field(..., gt=0)
    remaining_budget_inr: float
    within_budget: bool
    budget_status_label: str  # e.g., "Within Budget", "Tight Budget", "Over Budget"
    cost_assumptions: list[str] = Field(default_factory=list)
    money_saving_alternatives: list[str] = Field(default_factory=list)
    revision_notes: str = ""


class ActivitySlot(BaseModel):
    """Single scheduled activity block in a day's itinerary."""

    time_of_day: Literal["Morning", "Afternoon", "Evening"]
    time_window: str
    title: str
    location_name: str
    description: str
    duration_hours: float = Field(default=2.0, ge=0.5, le=10.0)
    estimated_cost_inr: float = Field(default=0.0, ge=0.0)
    transit_note: str = ""


class DayPlan(BaseModel):
    """Structured schedule for one day of the trip."""

    day_number: int = Field(..., ge=1)
    theme: str
    morning: ActivitySlot
    afternoon: ActivitySlot
    evening: ActivitySlot
    meal_suggestions: list[str] = Field(default_factory=list)
    day_estimated_cost_inr: float = Field(default=0.0, ge=0.0)


class ItineraryPlan(BaseModel):
    """Structured output produced by Agent 3 (Itinerary Agent)."""

    destination: str
    duration_days: int = Field(..., ge=1)
    overview: str
    days: list[DayPlan] = Field(..., min_length=1)
    packing_and_logistics_tips: list[str] = Field(default_factory=list)


class TravelPlannerState(TypedDict, total=False):
    """LangGraph shared state passed across the orchestrator and four agents."""

    request: dict[str, Any]
    destination_data: dict[str, Any]
    budget_data: dict[str, Any]
    itinerary_data: dict[str, Any]
    hotel_data: dict[str, Any]
    map_data: dict[str, Any]
    validation: dict[str, Any]
    revision_count: int
    max_revisions: int
    needs_revision: bool
    revision_reason: str
    agent_logs: list[dict[str, Any]]
    errors: list[str]
    mode: str
    final_plan: dict[str, Any]
