"""Optional Google Places hotel listing lookup (never returns live room rates)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import requests

from config import Config

logger = logging.getLogger(__name__)

_PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
_FIELD_MASK = (
    "places.id,places.displayName,places.formattedAddress,places.rating,"
    "places.googleMapsUri,places.priceLevel"
)


def search_hotels(destination: str) -> dict[str, Any]:
    """Return verified Google Places listings when configured, otherwise demo mode.

    Places search does not establish room availability or a booking price. Any
    rate shown elsewhere in the application is a separate planning estimate.
    """
    if not Config.GOOGLE_MAPS_API_KEY:
        return {"source": "demo", "listings": [], "warning": None, "retrieved_at": None}

    try:
        response = requests.post(
            _PLACES_URL,
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": Config.GOOGLE_MAPS_API_KEY,
                "X-Goog-FieldMask": _FIELD_MASK,
            },
            json={
                "textQuery": f"hotels in {destination}",
                "maxResultCount": 12,
            },
            timeout=10,
        )
        if not response.ok:
            raise requests.HTTPError(f"Google Places returned HTTP {response.status_code}")

        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Google Places returned an unexpected response.")
        listings: list[dict[str, Any]] = []
        raw_places = payload.get("places", [])
        places = raw_places if isinstance(raw_places, list) else []
        for index, place in enumerate(places):
            if not isinstance(place, dict):
                continue
            name_field = place.get("displayName")
            display_name = name_field.get("text") if isinstance(name_field, dict) else None
            if not display_name:
                continue
            price_level = place.get("priceLevel")
            tier = (
                "Budget"
                if price_level in {"PRICE_LEVEL_INEXPENSIVE", "PRICE_LEVEL_MODERATE"}
                else "Luxury"
                if price_level in {"PRICE_LEVEL_EXPENSIVE", "PRICE_LEVEL_VERY_EXPENSIVE"}
                else ("Budget", "Standard", "Luxury")[min(index // 4, 2)]
            )
            listings.append(
                {
                    "name": display_name,
                    "address": place.get("formattedAddress", "Address not returned by provider."),
                    "rating": place.get("rating"),
                    "google_maps_uri": place.get("googleMapsUri"),
                    "price_level": price_level,
                    "tier": tier,
                }
            )
        return {
            "source": "google_places",
            "listings": listings,
            "warning": None if listings else "Google Places returned no hotel listings for this search.",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
    except (requests.RequestException, ValueError, KeyError) as exc:
        logger.warning("Hotel listing lookup failed (%s)", type(exc).__name__)
        return {
            "source": "demo",
            "listings": [],
            "warning": (
                "Google Places listing lookup failed; showing illustrative demo categories. "
                "No hotel availability or rates were verified."
            ),
            "retrieved_at": None,
        }
