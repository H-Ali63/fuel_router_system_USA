"""
route_planner/utils/geo.py

Pure geometry helpers. No external API calls here.
Uses the Haversine formula for great-circle distance calculations.
"""
import math
from typing import Tuple


# Earth's radius in miles
EARTH_RADIUS_MILES = 3_958.8


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance in miles between two (lat, lon) points.
    Accurate enough for route segmentation purposes.
    """
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def point_to_segment_distance_miles(
    px: float, py: float,
    ax: float, ay: float,
    bx: float, by: float,
) -> float:
    """
    Minimum distance in miles from point P=(px,py) to the line segment A→B,
    approximated in lat/lon space (works well for short segments).
    """
    # Project P onto segment AB, clamp to [0,1]
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return haversine_miles(px, py, ax, ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    nearest_lat = ax + t * dx
    nearest_lon = ay + t * dy
    return haversine_miles(px, py, nearest_lat, nearest_lon)


def cumulative_distances_miles(waypoints: list[Tuple[float, float]]) -> list[float]:
    """
    Given a list of (lat, lon) waypoints (decoded route geometry),
    return a parallel list of cumulative distances in miles from the start.
    cumulative_distances[0] == 0.0 always.
    """
    distances = [0.0]
    for i in range(1, len(waypoints)):
        prev = waypoints[i - 1]
        curr = waypoints[i]
        distances.append(distances[-1] + haversine_miles(prev[0], prev[1], curr[0], curr[1]))
    return distances
