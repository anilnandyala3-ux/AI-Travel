from __future__ import annotations

from datetime import date, timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

import api
from config import Config
from agents.hotel_agent import run_hotel_agent
from database.db import create_user, get_travel_plan_by_id, init_db, save_travel_plan
from orchestrator.graph import generate_travel_plan
from orchestrator.state import TravelRequest
from utils.pdf_generator import generate_travel_plan_pdf


@pytest.fixture
def offline_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Config, "DATA_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(
        Config,
        "get_active_llm_provider",
        classmethod(lambda cls: None),
    )
    monkeypatch.setattr(
        "agents.hotel_agent.search_hotels",
        lambda destination: {
            "source": "demo",
            "listings": [],
            "warning": None,
            "retrieved_at": None,
        },
    )


def _request(**updates: object) -> TravelRequest:
    values: dict[str, object] = {
        "starting_location": "Mumbai",
        "destination_preference": "Jaipur",
        "budget_inr": 80000,
        "duration_days": 3,
        "travelers": 2,
        "start_date": date.today() + timedelta(days=14),
        "end_date": date.today() + timedelta(days=16),
        "travel_type": "Friends",
        "preferred_transport": "Train",
        "accommodation_preference": "Standard",
        "travel_preferences": ["Culture & history", "Food"],
    }
    values.update(updates)
    return TravelRequest.model_validate(values)


def test_offline_graph_runs_all_agents_and_reconciles_budget(offline_mode: None) -> None:
    plan = generate_travel_plan(_request())

    assert [entry["agent"] for entry in plan["agent_logs"]] == [
        "Destination Agent",
        "Hotel Agent",
        "Budget Agent",
        "Itinerary Agent",
        "Coordinator Agent",
    ]
    assert len(plan["itinerary"]["days"]) == 3
    assert plan["budget"]["total_estimated_cost_inr"] == sum(
        plan["budget"]["breakdown"].values()
    )
    assert plan["budget"]["within_budget"] is True
    assert plan["hotels"]["listings_verified"] is False
    assert plan["hotels"]["prices_verified"] is False
    assert plan["hotels"]["availability_checked"] is False
    assert plan["coordinator"]["checks"]["budget_total_recomputed"] is True


def test_coordinator_flags_over_budget_without_changing_request(offline_mode: None) -> None:
    plan = generate_travel_plan(_request(budget_inr=1000))

    assert plan["request"]["budget_inr"] == 1000
    assert plan["budget"]["within_budget"] is False
    assert plan["coordinator"]["budget_compatible"] is False
    assert plan["budget"]["money_saving_alternatives"]


def test_live_hotel_listing_never_becomes_a_verified_price(
    offline_mode: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "agents.hotel_agent.search_hotels",
        lambda destination: {
            "source": "google_places",
            "listings": [
                {
                    "tier": "Standard",
                    "name": "Example Places listing",
                    "address": "Jaipur",
                    "rating": 4.5,
                    "google_maps_uri": "https://maps.google.com/example",
                    "price_level": "PRICE_LEVEL_MODERATE",
                }
            ],
            "warning": None,
            "retrieved_at": "2026-12-09T00:00:00+00:00",
        },
    )
    state = {
        "request": _request().model_dump(mode="json"),
        "agent_logs": [],
    }

    hotel_data = run_hotel_agent(state)["hotel_data"]
    standard_option = next(
        item for item in hotel_data["options"] if item["tier"] == "Standard"
    )

    assert hotel_data["listings_verified"] is True
    assert hotel_data["availability_checked"] is False
    assert hotel_data["prices_verified"] is False
    assert standard_option["name"] == "Example Places listing"
    assert standard_option["estimated_nightly_rate_inr"] == 5000
    assert "not a live rate" in standard_option["rate_label"]


def test_request_rejects_reversed_dates() -> None:
    with pytest.raises(ValueError, match="End date"):
        _request(
            start_date=date.today() + timedelta(days=15),
            end_date=date.today() + timedelta(days=14),
        )


def test_request_requires_duration_to_match_travel_dates() -> None:
    with pytest.raises(ValueError, match="Duration must match"):
        _request(duration_days=4)


def test_api_creates_reads_maps_and_downloads_plan(
    offline_mode: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(Config, "DATABASE_PATH", tmp_path / "api-travel.db")
    monkeypatch.setattr(
        api,
        "build_map_data",
        lambda starting_location, destination_name, region_or_country, attractions: {
            "status": "ok",
            "markers": [],
            "route": None,
            "unresolved_locations": [],
        },
    )
    payload = _request().model_dump(mode="json")

    with TestClient(api.app) as client:
        auth = client.post(
            "/api/auth/register",
            json={"email": "planner@example.com", "password": "secure-password-123"},
        )
        assert auth.status_code == 201
        csrf = auth.json()["csrf_token"]
        payload["consent_to_storage"] = True
        created = client.post(
            "/api/plans",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        plan = created.json()
        plan_id = plan["id"]

        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/plans").json()[0]["id"] == plan_id
        assert client.get(f"/api/plans/{plan_id}").json()["id"] == plan_id
        assert client.get(f"/api/plans/{plan_id}/pdf").content.startswith(b"%PDF")
        assert client.post(
            f"/api/plans/{plan_id}/map",
            json={},
            headers={"X-CSRF-Token": csrf},
        ).json()["status"] == "ok"
        assert client.get(f"/api/plans/{plan_id}").json()["map_data"]["status"] == "ok"
        assert client.get("/api/plans/99999").status_code == 404


def test_plan_persists_to_sqlite_and_exports_pdf(
    offline_mode: None,
    tmp_path,
) -> None:
    plan = generate_travel_plan(_request())
    database_path = tmp_path / "test-travel.db"

    init_db(database_path)
    owner_user_id = create_user("owner@example.com", b"bcrypt-hash-for-db-test", db_path=database_path)
    plan_id = save_travel_plan(plan, owner_user_id, "test-consent-v1", database_path)
    restored = get_travel_plan_by_id(plan_id, owner_user_id, database_path)
    pdf = generate_travel_plan_pdf(restored)

    assert restored is not None
    assert restored["request"]["start_date"] == plan["request"]["start_date"]
    assert pdf.startswith(b"%PDF")
