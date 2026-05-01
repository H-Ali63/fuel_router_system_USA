"""
route_planner/services/fuel_stop_service.py

Core algorithm: given a decoded route, segment it into <=500-mile legs
and select the cheapest available fuel station for each required stop.

Algorithm
---------
1. Walk route geometry accumulating distance.
2. At ~85% of MAX_RANGE (425 mi), begin scanning a window of waypoints
   (up to 15% of MAX_RANGE ahead) for a fuel station.
3. Among all stations found in that window, pick the CHEAPEST one.
4. If no station found in window, expand radius and retry from same point.
5. Record stop; advance last_stop marker; continue.
"""
import logging
from django.conf import settings
from route_planner.utils.geo import cumulative_distances_miles
from route_planner.services.fuel_data_service import (
    find_stations_near_point,
    find_cheapest_station_near_segment,
)

logger = logging.getLogger(__name__)

MAX_RANGE     = settings.VEHICLE_MAX_RANGE_MILES           # 500
MPG           = settings.VEHICLE_MPG                        # 10
SEARCH_RADIUS = settings.FUEL_STATION_SEARCH_RADIUS_MILES   # 50

STOP_TRIGGER  = MAX_RANGE * 0.85   # start looking at 425 miles
STOP_HARD     = MAX_RANGE * 0.97   # must stop by 485 miles


def _gallons(miles: float) -> float:
    return miles / MPG


def _cost(miles: float, price: float) -> float:
    return _gallons(miles) * price


def _find_best_in_window(
    waypoints: list[tuple[float, float]],
    cum_dist:  list[float],
    start_idx: int,
    window_end_dist: float,
    radius_miles: float,
) -> tuple[dict | None, int]:
    """
    Scan waypoints from start_idx while cumulative distance < window_end_dist.
    Collect all fuel stations within radius_miles. Return the cheapest one
    and the index of the waypoint it was found at.
    """
    best_station = None
    best_idx     = start_idx

    for i in range(start_idx, len(waypoints)):
        if cum_dist[i] > window_end_dist:
            break
        lat, lon = waypoints[i]
        nearby = find_stations_near_point(lat, lon, radius_miles)
        if nearby.empty:
            continue
        row = nearby.iloc[0]
        candidate = {
            "name":             row["name"],
            "city":             row["city"],
            "state":            row["state"],
            "address":          row.get("address", ""),
            "price_per_gallon": round(float(row["price"]), 3),
            "lat":              float(row["lat"]),
            "lon":              float(row["lon"]),
        }
        if best_station is None or candidate["price_per_gallon"] < best_station["price_per_gallon"]:
            best_station = candidate
            best_idx     = i

    return best_station, best_idx


def compute_fuel_stops(
    waypoints: list[tuple[float, float]],
    total_distance_miles: float,
) -> dict:
    """
    Compute optimal (cheapest) fuel stops along a route.

    Returns
    -------
    dict with keys: fuel_stops, total_fuel_cost, total_gallons, warnings
    """
    warnings:   list[str]  = []
    fuel_stops: list[dict] = []

    if not waypoints or total_distance_miles <= 0:
        return _empty("No waypoints provided.")

    cum_dist = cumulative_distances_miles(waypoints)

    # ── Short route: single fill-up at start ──────────────────────────────────
    if total_distance_miles <= MAX_RANGE:
        return _short_route(waypoints, cum_dist, total_distance_miles, warnings)

    # ── Multi-stop route ──────────────────────────────────────────────────────
    last_stop_cum = 0.0   # cum distance at last stop (start = 0)
    stop_num      = 1
    i             = 0

    while i < len(waypoints) - 1:
        dist_since_last = cum_dist[i] - last_stop_cum
        remaining       = total_distance_miles - cum_dist[i]

        trigger = dist_since_last >= STOP_TRIGGER
        hard    = dist_since_last >= STOP_HARD

        if not (trigger or hard):
            i += 1
            continue

        # Window end: up to MAX_RANGE from last stop (can't go further)
        window_end_cum = last_stop_cum + MAX_RANGE

        # First try within normal search radius
        station, stop_idx = _find_best_in_window(
            waypoints, cum_dist, i, window_end_cum, SEARCH_RADIUS
        )

        # If nothing found, expand radius to 100 miles
        if station is None:
            station, stop_idx = _find_best_in_window(
                waypoints, cum_dist, i, window_end_cum, SEARCH_RADIUS * 2
            )

        leg_miles = cum_dist[stop_idx] - last_stop_cum if station else cum_dist[i] - last_stop_cum
        gallons   = round(_gallons(leg_miles), 2)

        if station:
            cost = round(_cost(leg_miles, station["price_per_gallon"]), 2)
            fuel_stops.append({
                "stop_number":        stop_num,
                "location":           f"{station['city']}, {station['state']}",
                "name":               station["name"],
                "address":            station["address"],
                "lat":                station["lat"],
                "lon":                station["lon"],
                "price_per_gallon":   station["price_per_gallon"],
                "leg_distance_miles": round(leg_miles, 2),
                "gallons_filled":     gallons,
                "cost":               cost,
            })
            logger.info("Stop %d: %s @ $%.3f | %.0f mi | $%.2f",
                        stop_num, station["city"], station["price_per_gallon"], leg_miles, cost)
            last_stop_cum = cum_dist[stop_idx]
            i             = stop_idx + 1
        else:
            # Absolute fallback: no station found anywhere — record and continue
            wp_lat, wp_lon = waypoints[i]
            msg = (f"No fuel station found near route point ({wp_lat:.3f}, {wp_lon:.3f}). "
                   "Cost for this leg recorded as $0.")
            warnings.append(msg)
            logger.warning(msg)
            fuel_stops.append({
                "stop_number":        stop_num,
                "location":           f"({wp_lat:.3f}, {wp_lon:.3f})",
                "name":               "No station found",
                "address":            "",
                "lat":                wp_lat,
                "lon":                wp_lon,
                "price_per_gallon":   None,
                "leg_distance_miles": round(leg_miles, 2),
                "gallons_filled":     gallons,
                "cost":               0.0,
            })
            last_stop_cum = cum_dist[i]
            i += 1

        stop_num += 1

    # ── Final leg cost (last stop → destination) ───────────────────────────────
    final_leg = total_distance_miles - last_stop_cum
    if final_leg > 1.0:
        final_gallons = round(_gallons(final_leg), 2)
        last_price = (
            fuel_stops[-1]["price_per_gallon"]
            if fuel_stops and fuel_stops[-1]["price_per_gallon"] is not None
            else 0.0
        )
        final_cost = round(_cost(final_leg, last_price), 2)
        fuel_stops[-1]["cost"]            = round(fuel_stops[-1]["cost"] + final_cost, 2)
        fuel_stops[-1]["gallons_filled"]  = round(fuel_stops[-1]["gallons_filled"] + final_gallons, 2)
        fuel_stops[-1]["leg_distance_miles"] = round(
            fuel_stops[-1]["leg_distance_miles"] + final_leg, 2
        )

    total_cost    = round(sum(s["cost"]            for s in fuel_stops), 2)
    total_gallons = round(sum(s["gallons_filled"]  for s in fuel_stops), 2)

    return {
        "fuel_stops":       fuel_stops,
        "total_fuel_cost":  total_cost,
        "total_gallons":    total_gallons,
        "warnings":         warnings,
    }


def _short_route(waypoints, cum_dist, total_distance_miles, warnings):
    """Handle routes under 500 miles — single fill-up at start."""
    lat, lon = waypoints[0]
    station  = find_cheapest_station_near_segment(lat, lon, SEARCH_RADIUS * 2)
    gallons  = round(_gallons(total_distance_miles), 2)

    if station:
        cost = round(_cost(total_distance_miles, station["price_per_gallon"]), 2)
        return {
            "fuel_stops": [{
                "stop_number":        1,
                "location":           f"{station['city']}, {station['state']}",
                "name":               station["name"],
                "address":            station["address"],
                "lat":                station["lat"],
                "lon":                station["lon"],
                "price_per_gallon":   station["price_per_gallon"],
                "leg_distance_miles": round(total_distance_miles, 2),
                "gallons_filled":     gallons,
                "cost":               cost,
                "note":               "Fill up at start of journey",
            }],
            "total_fuel_cost": cost,
            "total_gallons":   gallons,
            "warnings":        warnings,
        }
    else:
        warnings.append("No fuel station found near start location.")
        return {"fuel_stops": [], "total_fuel_cost": 0.0, "total_gallons": gallons, "warnings": warnings}


def _empty(msg):
    return {"fuel_stops": [], "total_fuel_cost": 0.0, "total_gallons": 0.0, "warnings": [msg]}
