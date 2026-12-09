"""Real geocoding and routing service using OpenStreetMap (Nominatim & OSRM) or Google Maps.

Strictly avoids inventing coordinates or routes when external geocoding is unavailable.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests

from config import Config

logger = logging.getLogger(__name__)

# Simple in-memory geocode cache to avoid redundant Nominatim calls during a session
_GEOCODE_CACHE: dict[str, dict[str, Any] | None] = {}
_NOMINATIM_LOCK = threading.Lock()
_LAST_NOMINATIM_REQUEST = 0.0


def geocode_place(query: str, country_bias: str = "") -> dict[str, Any] | None:
    """Resolve a place name to real latitude/longitude via OpenStreetMap Nominatim.

    Returns None if the location cannot be verified via the geocoding API.
    Never invents or fabricates coordinates.
    """
    cleaned = " ".join(query.strip().split())
    if not cleaned:
        return None

    cache_key = f"{cleaned.lower()}|{country_bias.lower()}"
    if cache_key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[cache_key]

    search_query = f"{cleaned}, {country_bias}" if country_bias and country_bias.lower() not in cleaned.lower() else cleaned

    # Optional Google Maps Geocoding if API key is configured
    if Config.GOOGLE_MAPS_API_KEY:
        try:
            resp = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": search_query, "key": Config.GOOGLE_MAPS_API_KEY},
                timeout=8,
            )
            if resp.ok:
                payload = resp.json()
                if not isinstance(payload, dict):
                    raise ValueError("Google Maps returned an unexpected response.")
                raw_results = payload.get("results")
                results = raw_results if isinstance(raw_results, list) else []
                if results:
                    loc = results[0]["geometry"]["location"]
                    data = {
                        "name": cleaned,
                        "display_name": results[0].get("formatted_address", cleaned),
                        "lat": float(loc["lat"]),
                        "lon": float(loc["lng"]),
                        "source": "google_maps",
                    }
                    _GEOCODE_CACHE[cache_key] = data
                    return data
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            logger.warning("Google Maps geocoding failed (%s)", type(exc).__name__)

    # Default: OpenStreetMap Nominatim (no API key required), limited to its
    # public-service rate policy even when multiple sessions request a map.
    global _LAST_NOMINATIM_REQUEST
    try:
        with _NOMINATIM_LOCK:
            elapsed = time.monotonic() - _LAST_NOMINATIM_REQUEST
            if elapsed < 1.0:
                time.sleep(1.0 - elapsed)
            _LAST_NOMINATIM_REQUEST = time.monotonic()
            resp = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": search_query, "format": "json", "limit": 1},
                headers={"User-Agent": Config.NOMINATIM_USER_AGENT},
                timeout=8,
            )
        if resp.ok:
            items = resp.json()
            if isinstance(items, list) and items:
                top = items[0]
                if not isinstance(top, dict):
                    raise ValueError("Nominatim returned an unexpected result.")
                data = {
                    "name": cleaned,
                    "display_name": top.get("display_name", cleaned),
                    "lat": float(top["lat"]),
                    "lon": float(top["lon"]),
                    "source": "openstreetmap_nominatim",
                }
                _GEOCODE_CACHE[cache_key] = data
                return data
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logger.warning("Nominatim geocoding failed (%s)", type(exc).__name__)

    _GEOCODE_CACHE[cache_key] = None
    return None


def fetch_osrm_route(
    origin: dict[str, Any], destination: dict[str, Any]
) -> dict[str, Any] | None:
    """Fetch a real driving route geometry and distance/duration from OSRM.

    Returns None if OSRM cannot compute a route (e.g., separated by ocean or offline).
    """
    try:
        coords = f"{origin['lon']},{origin['lat']};{destination['lon']},{destination['lat']}"
        resp = requests.get(
            f"https://router.project-osrm.org/route/v1/driving/{coords}",
            params={"overview": "full", "geometries": "geojson"},
            headers={"User-Agent": Config.NOMINATIM_USER_AGENT},
            timeout=8,
        )
        if not resp.ok:
            return None
        payload = resp.json()
        routes = payload.get("routes") or []
        if not routes:
            return None
        route = routes[0]
        # Convert GeoJSON [lon, lat] pairs to Leaflet [lat, lon] pairs
        raw_coords = route.get("geometry", {}).get("coordinates", [])
        latlngs = [[pt[1], pt[0]] for pt in raw_coords if len(pt) >= 2]
        return {
            "distance_km": round(float(route.get("distance", 0)) / 1000.0, 1),
            "duration_hours": round(float(route.get("duration", 0)) / 3600.0, 1),
            "coordinates": latlngs,
            "source": "osrm_driving",
        }
    except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
        logger.warning("OSRM route lookup failed (%s)", type(exc).__name__)
        return None


def build_map_data(
    starting_location: str,
    destination_name: str,
    region_or_country: str,
    attractions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build verified map markers and optional real OSRM route for the UI.

    Only real geocoded locations are included as map markers. Any locations that
    could not be geocoded are reported in `unresolved_locations`.
    """
    unresolved: list[str] = []
    markers: list[dict[str, Any]] = []

    origin_geo = geocode_place(starting_location)
    if origin_geo:
        markers.append(
            {
                "role": "origin",
                "label": f"Start: {starting_location}",
                "display_name": origin_geo["display_name"],
                "lat": origin_geo["lat"],
                "lon": origin_geo["lon"],
                "category": "Starting Location",
                "source": origin_geo["source"],
            }
        )
    else:
        unresolved.append(starting_location)

    dest_geo = geocode_place(destination_name, country_bias=region_or_country)
    if dest_geo:
        markers.append(
            {
                "role": "destination",
                "label": destination_name,
                "display_name": dest_geo["display_name"],
                "lat": dest_geo["lat"],
                "lon": dest_geo["lon"],
                "category": "Primary Destination",
                "source": dest_geo["source"],
            }
        )
    else:
        unresolved.append(destination_name)

    # Geocode top attractions scoped to destination_name
    for attr in attractions[:6]:
        attr_name = str(attr.get("name", "")).strip()
        if not attr_name:
            continue
        geo = geocode_place(f"{attr_name}, {destination_name}")
        if not geo and region_or_country:
            geo = geocode_place(attr_name, country_bias=region_or_country)
        if geo:
            markers.append(
                {
                    "role": "attraction",
                    "label": attr_name,
                    "display_name": geo["display_name"],
                    "lat": geo["lat"],
                    "lon": geo["lon"],
                    "category": attr.get("category", "Attraction"),
                    "description": attr.get("description", ""),
                    "source": geo["source"],
                }
            )
        else:
            unresolved.append(attr_name)

    route = None
    if origin_geo and dest_geo:
        route = fetch_osrm_route(origin_geo, dest_geo)

    status = "ok" if markers else "unavailable"
    return {
        "status": status,
        "provider": "google_maps" if Config.GOOGLE_MAPS_API_KEY else "openstreetmap",
        "google_maps_api_key_present": bool(Config.GOOGLE_MAPS_API_KEY),
        "origin": origin_geo,
        "destination": dest_geo,
        "markers": markers,
        "route": route,
        "unresolved_locations": unresolved,
    }
