"""
route_planner/services/fuel_data_service.py

Loads fuel station data from the CSV file once at startup (module-level cache).
Provides spatial search — finds the cheapest station within a given radius
of a lat/lon point.

Design principle: zero external API calls. All lookups are local.
"""
import logging
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
from django.conf import settings

from route_planner.utils.geo import haversine_miles, point_to_segment_distance_miles

logger = logging.getLogger(__name__)


# ── State geocoding lookup (centre coordinates for each US state) ─────────────
# Used to approximate lat/lon for stations that only have City+State in dataset.
STATE_CENTERS: dict[str, tuple[float, float]] = {
    "AL": (32.806671, -86.791130), "AK": (61.370716, -152.404419),
    "AZ": (33.729759, -111.431221), "AR": (34.969704, -92.373123),
    "CA": (36.116203, -119.681564), "CO": (39.059811, -105.311104),
    "CT": (41.597782, -72.755371), "DE": (39.318523, -75.507141),
    "FL": (27.766279, -81.686783), "GA": (33.040619, -83.643074),
    "HI": (21.094318, -157.498337), "ID": (44.240459, -114.478828),
    "IL": (40.349457, -88.986137), "IN": (39.849426, -86.258278),
    "IA": (42.011539, -93.210526), "KS": (38.526600, -96.726486),
    "KY": (37.668140, -84.670067), "LA": (31.169960, -91.867805),
    "ME": (44.693947, -69.381927), "MD": (39.063946, -76.802101),
    "MA": (42.230171, -71.530106), "MI": (43.326618, -84.536095),
    "MN": (45.694454, -93.900192), "MS": (32.741646, -89.678696),
    "MO": (38.456085, -92.288368), "MT": (46.921925, -110.454353),
    "NE": (41.125370, -98.268082), "NV": (38.313515, -117.055374),
    "NH": (43.452492, -71.563896), "NJ": (40.298904, -74.521011),
    "NM": (34.840515, -106.248482), "NY": (42.165726, -74.948051),
    "NC": (35.630066, -79.806419), "ND": (47.528912, -99.784012),
    "OH": (40.388783, -82.764915), "OK": (35.565342, -96.928917),
    "OR": (44.572021, -122.070938), "PA": (40.590752, -77.209755),
    "RI": (41.680893, -71.511780), "SC": (33.856892, -80.945007),
    "SD": (44.299782, -99.438828), "TN": (35.747845, -86.692345),
    "TX": (31.054487, -97.563461), "UT": (40.150032, -111.862434),
    "VT": (44.045876, -72.710686), "VA": (37.769337, -78.169968),
    "WA": (47.400902, -121.490494), "WV": (38.491226, -80.954453),
    "WI": (44.268543, -89.616508), "WY": (42.755966, -107.302490),
}

# Precise coordinates for cities that appear in the dataset
CITY_COORDS: dict[str, tuple[float, float]] = {
    "Amarillo,TX":        (35.2220, -101.8313),
    "Albuquerque,NM":     (35.0844, -106.6504),
    "Salina,KS":          (38.8403, -97.6114),
    "North Platte,NE":    (41.1239, -100.7654),
    "Des Moines,IA":      (41.5868, -93.6250),
    "Columbia,MO":        (38.9517, -92.3341),
    "Springfield,MO":     (37.2153, -93.2982),
    "Memphis,TN":         (35.1495, -90.0490),
    "Chattanooga,TN":     (35.0456, -85.3097),
    "Atlanta,GA":         (33.7490, -84.3880),
    "Florence,SC":        (34.1954, -79.7626),
    "Rocky Mount,NC":     (35.9382, -77.7905),
    "Durham,NC":          (35.9940, -78.8986),
    "Richmond,VA":        (37.5407, -77.4360),
    "Baltimore,MD":       (39.2904, -76.6122),
    "Philadelphia,PA":    (39.9526, -75.1652),
    "New York,NY":        (40.7128, -74.0060),
    "Albany,NY":          (42.6526, -73.7562),
    "Syracuse,NY":        (43.0481, -76.1474),
    "Buffalo,NY":         (42.8864, -78.8784),
    "Cleveland,OH":       (41.4993, -81.6944),
    "Toledo,OH":          (41.6528, -83.5379),
    "Detroit,MI":         (42.3314, -83.0458),
    "Kalamazoo,MI":       (42.2917, -85.5872),
    "Chicago,IL":         (41.8781, -87.6298),
    "Gary,IN":            (41.5934, -87.3464),
    "Indianapolis,IN":    (39.7684, -86.1581),
    "Louisville,KY":      (38.2527, -85.7585),
    "Cincinnati,OH":      (39.1031, -84.5120),
    "Dayton,OH":          (39.7589, -84.1916),
    "Columbus,OH":        (39.9612, -82.9988),
    "Pittsburgh,PA":      (40.4406, -79.9959),
    "Harrisburg,PA":      (40.2732, -76.8867),
    "Allentown,PA":       (40.6023, -75.4714),
    "Scranton,PA":        (41.4090, -75.6624),
    "Hartford,CT":        (41.7658, -72.6851),
    "Springfield,MA":     (42.1015, -72.5898),
    "Manchester,NH":      (42.9956, -71.4548),
    "Portland,ME":        (43.6591, -70.2568),
    "Providence,RI":      (41.8240, -71.4128),
    "Boston,MA":          (42.3601, -71.0589),
    "Worcester,MA":       (42.2626, -71.8023),
    "Seattle,WA":         (47.6062, -122.3321),
    "Portland,OR":        (45.5051, -122.6750),
    "Medford,OR":         (42.3265, -122.8756),
    "Sacramento,CA":      (38.5816, -121.4944),
    "Fresno,CA":          (36.7378, -119.7871),
    "Los Angeles,CA":     (34.0522, -118.2437),
    "San Diego,CA":       (32.7157, -117.1611),
    "Tucson,AZ":          (32.2226, -110.9747),
    "El Paso,TX":         (31.7619, -106.4850),
    "San Antonio,TX":     (29.4241, -98.4936),
    "Austin,TX":          (30.2672, -97.7431),
    "Dallas,TX":          (32.7767, -96.7970),
    "Ft Smith,AR":        (35.3859, -94.3985),
    "Little Rock,AR":     (34.7465, -92.2896),
    "Jackson,MS":         (32.2988, -90.1848),
    "Shreveport,LA":      (32.5252, -93.7502),
    "Baton Rouge,LA":     (30.4515, -91.1871),
    "New Orleans,LA":     (29.9511, -90.0715),
    "Meridian,MS":        (32.3643, -88.7037),
    "Birmingham,AL":      (33.5186, -86.8104),
    "Huntsville,AL":      (34.7304, -86.5861),
    "Nashville,TN":       (36.1627, -86.7816),
    "Knoxville,TN":       (35.9606, -83.9207),
    "Asheville,NC":       (35.5951, -82.5515),
    "Charlotte,NC":       (35.2271, -80.8431),
    "Greenville,SC":      (34.8526, -82.3940),
    "Columbia,SC":        (34.0007, -81.0348),
    "Savannah,GA":        (32.0835, -81.0998),
    "Jacksonville,FL":    (30.3322, -81.6557),
    "Gainesville,FL":     (29.6516, -82.3248),
    "Orlando,FL":         (28.5383, -81.3792),
    "Tampa,FL":           (27.9506, -82.4572),
    "Miami,FL":           (25.7617, -80.1918),
    "Pensacola,FL":       (30.4213, -87.2169),
    "Mobile,AL":          (30.6954, -88.0399),
    "Gulfport,MS":        (30.3674, -89.0928),
    "Oklahoma City,OK":   (35.4676, -97.5164),
    "Tulsa,OK":           (36.1540, -95.9928),
    "Hays,KS":            (38.8789, -99.3268),
    "Topeka,KS":          (39.0473, -95.6752),
    "Sioux City,IA":      (42.4999, -96.4003),
    "Sioux Falls,SD":     (43.5446, -96.7311),
    "Rapid City,SD":      (44.0805, -103.2310),
    "Billings,MT":        (45.7833, -108.5007),
    "Missoula,MT":        (46.8721, -113.9940),
    "Boise,ID":           (43.6150, -116.2023),
    "Salt Lake City,UT":  (40.7608, -111.8910),
    "Provo,UT":           (40.2338, -111.6585),
    "Reno,NV":            (39.5296, -119.8138),
    "Las Vegas,NV":       (36.1699, -115.1398),
    "Flagstaff,AZ":       (35.1983, -111.6513),
    "Santa Fe,NM":        (35.6870, -105.9378),
    "Pueblo,CO":          (38.2544, -104.6091),
    "Denver,CO":          (39.7392, -104.9903),
    "Fort Collins,CO":    (40.5853, -105.0844),
    "Cheyenne,WY":        (41.1400, -104.8202),
    "Sheridan,WY":        (44.7972, -106.9562),
    "Fargo,ND":           (46.8772, -96.7898),
    "Bismarck,ND":        (46.8083, -100.7837),
    "Brookings,SD":       (44.3114, -96.7984),
    "Kansas City,MO":     (39.0997, -94.5786),
    "St Louis,MO":        (38.6270, -90.1994),
    "Champaign,IL":       (40.1164, -88.2434),
    "Bloomington,IL":     (40.4842, -88.9937),
    "Rockford,IL":        (42.2711, -89.0940),
    "Milwaukee,WI":       (43.0389, -87.9065),
    "Madison,WI":         (43.0731, -89.4012),
    "La Crosse,WI":       (43.8014, -91.2396),
    "Rochester,MN":       (44.0121, -92.4802),
    "Minneapolis,MN":     (44.9778, -93.2650),
    "St Cloud,MN":        (45.5579, -94.1632),
    "Worthington,MN":     (43.6197, -95.5966),
}


@lru_cache(maxsize=1)
def load_fuel_stations() -> pd.DataFrame:
    """
    Load and enrich fuel station CSV. Called once; result is cached.

    Enrichment adds 'lat' and 'lon' columns using the city/state lookup.
    Stations without resolvable coordinates are dropped with a warning.
    """
    path = Path(settings.FUEL_DATA_PATH)
    if not path.exists():
        raise FileNotFoundError(f"Fuel data not found at: {path}")

    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]

    # Normalise the price column
    df = df.rename(columns={"Retail Price": "price", "Truckstop Name": "name",
                             "City": "city", "State": "state",
                             "Address": "address"})
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df = df.dropna(subset=["price"])

    # Resolve coordinates
    lats, lons = [], []
    for _, row in df.iterrows():
        key = f"{row['city']},{row['state']}"
        if key in CITY_COORDS:
            lat, lon = CITY_COORDS[key]
        elif row["state"] in STATE_CENTERS:
            lat, lon = STATE_CENTERS[row["state"]]
            logger.debug("Using state centre for %s", key)
        else:
            lat, lon = None, None
            logger.warning("Cannot resolve coordinates for %s", key)
        lats.append(lat)
        lons.append(lon)

    df["lat"] = lats
    df["lon"] = lons
    df = df.dropna(subset=["lat", "lon"])

    logger.info("Loaded %d fuel stations from %s", len(df), path)
    return df.reset_index(drop=True)


def find_stations_near_point(
    lat: float,
    lon: float,
    radius_miles: float,
) -> pd.DataFrame:
    """
    Return all stations within radius_miles of (lat, lon), sorted by price asc.
    """
    df = load_fuel_stations()
    if df.empty:
        return df

    df = df.copy()
    df["distance_miles"] = df.apply(
        lambda r: haversine_miles(lat, lon, r["lat"], r["lon"]), axis=1
    )
    nearby = df[df["distance_miles"] <= radius_miles].sort_values("price")
    return nearby.reset_index(drop=True)


def find_cheapest_station_near_segment(
    seg_lat: float,
    seg_lon: float,
    radius_miles: float,
) -> Optional[dict]:
    """
    Find the cheapest fuel station within radius_miles of a route waypoint.
    Returns a dict or None if no station found.
    """
    nearby = find_stations_near_point(seg_lat, seg_lon, radius_miles)
    if nearby.empty:
        return None

    best = nearby.iloc[0]
    return {
        "name":              best["name"],
        "city":              best["city"],
        "state":             best["state"],
        "address":           best.get("address", ""),
        "price_per_gallon":  round(float(best["price"]), 3),
        "lat":               float(best["lat"]),
        "lon":               float(best["lon"]),
        "distance_from_route_miles": round(float(best["distance_miles"]), 1),
    }
