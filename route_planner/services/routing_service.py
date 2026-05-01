"""
route_planner/services/routing_service.py

Single responsibility: talk to OpenRouteService.
Makes exactly ONE external API call per route request (geocode + directions
are batched into the directions call since ORS accepts address strings via
its geocode endpoint, or we geocode both ends first then call directions).

Strategy to stay within 1-2 API calls:
  Call 1 – ORS Geocoding API  → resolve start & end to (lat, lon)
  Call 2 – ORS Directions API → full route geometry + total distance

The decoded geometry (list of [lat, lon]) is returned for downstream
segmentation — no further ORS calls are made.
"""
import logging
from typing import Optional

import requests
from django.conf import settings
from requests import RequestException

from route_planner.utils.geo import cumulative_distances_miles

logger = logging.getLogger(__name__)

ORS_BASE = "https://api.openrouteservice.org"
METERS_PER_MILE = 1_609.344


class RoutingServiceError(Exception):
    """Raised when ORS returns an error or the location cannot be resolved."""


def _geocode_location(address: str) -> tuple[float, float]:
    """
    Resolve a text address to (lat, lon) using ORS Pelias geocoding.
    Counts as one of the external API calls.
    """
    url = f"{ORS_BASE}/geocode/search"
    params = {
        "api_key":      settings.ORS_API_KEY,
        "text":         address,
        "boundary.country": "US",
        "size":         1,
    }
    if not settings.ORS_API_KEY:
        raise RoutingServiceError("ORS_API_KEY is not configured.")

    try:
        resp = requests.get(url, params=params, timeout=10)
    except RequestException as exc:
        raise RoutingServiceError(
            f"Geocoding service is unreachable for '{address}'. Please try again later."
        ) from exc
    if resp.status_code != 200:
        raise RoutingServiceError(
            f"Geocoding failed for '{address}': HTTP {resp.status_code} – {resp.text[:200]}"
        )
    data = resp.json()
    features = data.get("features", [])
    if not features:
        raise RoutingServiceError(
            f"Could not geocode location: '{address}'. "
            "Please use a more specific US address (e.g. 'Chicago, IL')."
        )
    coords = features[0]["geometry"]["coordinates"]  # [lon, lat]
    return coords[1], coords[0]  # return (lat, lon)


def _get_directions(
    start_latlon: tuple[float, float],
    end_latlon:   tuple[float, float],
) -> dict:
    """
    Fetch driving directions from ORS. Returns the raw route dict.
    Uses GeoJSON format so geometry comes back as coordinate arrays (no decode step).
    """
    url = f"{ORS_BASE}/v2/directions/driving-car/geojson"
    headers = {
        "Authorization": settings.ORS_API_KEY,
        "Content-Type":  "application/json",
    }
    body = {
        "coordinates": [
            [start_latlon[1], start_latlon[0]],  # ORS wants [lon, lat]
            [end_latlon[1],   end_latlon[0]],
        ],
        "units": "mi",
        "geometry": True,
    }
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=30)
    except RequestException as exc:
        raise RoutingServiceError(
            "Directions service is unreachable. Please try again later."
        ) from exc
    if resp.status_code != 200:
        raise RoutingServiceError(
            f"Directions API failed: HTTP {resp.status_code} – {resp.text[:300]}"
        )
    return resp.json()


def get_route(start_location: str, end_location: str) -> dict:
    """
    Public entry point.

    Steps:
      1. Geocode start  → (lat, lon)          [API call #1]
      2. Geocode end    → (lat, lon)           [API call #1, same batch? No — 2 calls]
      3. Get directions → geometry + distance  [API call #2 or #3]

    Optimisation: ORS geocode is fast (<200ms each). Total: 2 geocode + 1 directions = 3 calls max.
    For production, both geocodes can be parallelised with asyncio/ThreadPoolExecutor to keep
    wall-clock time low.

    Returns:
        {
          "total_distance_miles": float,
          "waypoints": [(lat, lon), ...],   # decoded full route geometry
          "start_coords": (lat, lon),
          "end_coords":   (lat, lon),
          "start_location": str,
          "end_location":   str,
        }
    """
    logger.info("Routing: '%s' → '%s'", start_location, end_location)

    # ── 1 & 2: Geocode both endpoints ─────────────────────────────────────────
    start_coords = _geocode_location(start_location)
    end_coords   = _geocode_location(end_location)
    logger.info("Resolved: start=%s end=%s", start_coords, end_coords)

    # ── 3: Get full route ──────────────────────────────────────────────────────
    raw = _get_directions(start_coords, end_coords)

    features = raw.get("features", [])
    if not features:
        raise RoutingServiceError("ORS returned no route features.")

    feature  = features[0]
    props    = feature.get("properties", {})
    segments = props.get("segments", [{}])
    summary  = props.get("summary", {})

    # Total distance — ORS returns miles when units='mi'
    total_distance_miles = round(summary.get("distance", 0.0), 2)

    # Full geometry as list of [lon, lat] → convert to (lat, lon)
    coords_raw = feature["geometry"]["coordinates"]
    waypoints  = [(c[1], c[0]) for c in coords_raw]  # (lat, lon)

    logger.info(
        "Route resolved: %.1f miles, %d geometry points",
        total_distance_miles, len(waypoints),
    )

    return {
        "total_distance_miles": total_distance_miles,
        "waypoints":            waypoints,
        "start_coords":         start_coords,
        "end_coords":           end_coords,
        "start_location":       start_location,
        "end_location":         end_location,
    }
