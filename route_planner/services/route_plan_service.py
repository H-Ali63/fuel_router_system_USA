"""
route_planner/services/route_plan_service.py

Orchestrator service — the only place views interact with.
Calls routing_service → fuel_stop_service and assembles the final response.
"""
import logging
from django.conf import settings

from route_planner.services.routing_service   import get_route, RoutingServiceError
from route_planner.services.fuel_stop_service import compute_fuel_stops

logger = logging.getLogger(__name__)


class RoutePlanError(Exception):
    """Raised for any business-logic or API error during route planning."""


def plan_route(start_location: str, end_location: str) -> dict:
    """
    Full pipeline:
      1. Get route from ORS (geocode + directions)
      2. Compute optimal fuel stops
      3. Return unified response dict

    Raises RoutePlanError on any failure so views don't need try/except logic.
    """
    start_location = start_location.strip()
    end_location   = end_location.strip()

    if not start_location or not end_location:
        raise RoutePlanError("Both 'start_location' and 'end_location' are required.")

    # ── Step 1: Route ─────────────────────────────────────────────────────────
    try:
        route = get_route(start_location, end_location)
    except RoutingServiceError as exc:
        raise RoutePlanError(str(exc)) from exc

    total_distance = route["total_distance_miles"]
    waypoints      = route["waypoints"]

    # ── Step 2: Fuel stops ────────────────────────────────────────────────────
    fuel_result = compute_fuel_stops(waypoints, total_distance)

    # ── Step 3: Assemble response ─────────────────────────────────────────────
    response = {
        "start_location":    route["start_location"],
        "end_location":      route["end_location"],
        "start_coords":      {"lat": route["start_coords"][0], "lon": route["start_coords"][1]},
        "end_coords":        {"lat": route["end_coords"][0],   "lon": route["end_coords"][1]},
        "total_distance_miles": total_distance,
        "vehicle": {
            "max_range_miles":  settings.VEHICLE_MAX_RANGE_MILES,
            "mpg":              settings.VEHICLE_MPG,
            "tank_gallons":     settings.VEHICLE_TANK_GALLONS,
        },
        "fuel_stops":        fuel_result["fuel_stops"],
        "total_gallons":     fuel_result["total_gallons"],
        "total_fuel_cost":   fuel_result["total_fuel_cost"],
        "warnings":          fuel_result["warnings"],
        # Lightweight route geometry for map rendering (every 10th point to reduce payload)
        "route_geometry": [
            {"lat": lat, "lon": lon}
            for lat, lon in waypoints[::10]
        ],
    }

    logger.info(
        "Plan complete: %s → %s | %.1f mi | %d stops | $%.2f total",
        start_location, end_location,
        total_distance,
        len(fuel_result["fuel_stops"]),
        fuel_result["total_fuel_cost"],
    )
    return response
