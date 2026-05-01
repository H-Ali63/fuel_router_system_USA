# Fuel Route Planner API

A production-ready Django REST API that plans optimal fuel stops between two US locations.

## Tech Stack
- **Django 5.1** + **Django REST Framework 3.15**
- **OpenRouteService** (free, open-source routing API)
- **Pandas** for fuel data processing
- **Geopy/Haversine** for distance calculations

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Get a free ORS API key
Sign up at https://openrouteservice.org/dev/#/signup (free tier: 2000 requests/day)

### 3. Configure environment
```bash
cp .env.example .env
# Edit .env — set ORS_API_KEY
```

### 4. Run
```bash
python manage.py runserver
```

## API

### POST /api/route/plan/

**Request:**
```json
{
  "start_location": "Chicago, IL",
  "end_location": "Los Angeles, CA"
}
```

**Response:**
```json
{
  "start_location": "Chicago, IL",
  "end_location": "Los Angeles, CA",
  "start_coords": {"lat": 41.878, "lon": -87.629},
  "end_coords":   {"lat": 34.052, "lon": -118.243},
  "total_distance_miles": 2017.4,
  "vehicle": {
    "max_range_miles": 500,
    "mpg": 10,
    "tank_gallons": 50
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "location": "Kansas City, MO",
      "name": "Flying J #104",
      "address": "4004 I-35 Exit 200",
      "lat": 39.099,
      "lon": -94.578,
      "price_per_gallon": 3.239,
      "leg_distance_miles": 425.0,
      "gallons_filled": 42.5,
      "cost": 137.65
    }
  ],
  "total_gallons": 201.74,
  "total_fuel_cost": 672.18,
  "warnings": [],
  "route_geometry": [{"lat": 41.878, "lon": -87.629}, ...]
}
```

## Architecture

```
views.py (thin HTTP layer)
    └── route_plan_service.py (orchestrator)
            ├── routing_service.py     → ORS API (2-3 calls max)
            ├── fuel_stop_service.py   → core algorithm (no API calls)
            └── fuel_data_service.py   → CSV loader (cached, no API calls)
                    └── geo.py         → Haversine math
```

## Algorithm

1. **Geocode** start + end via ORS (2 API calls)
2. **Get directions** as GeoJSON geometry (1 API call)
3. **Walk the route** geometry point-by-point
4. **Every ~425 miles** (85% of 500 max range), find the cheapest fuel station within 50 miles
5. **Calculate** gallons and cost per leg
6. Total = sum of all leg costs

## Vehicle Constants (settings.py)
| Constant | Value |
|---|---|
| Max range | 500 miles |
| Fuel efficiency | 10 MPG |
| Tank size | 50 gallons |
| Stop trigger | 425 miles (85% of max) |
| Station search radius | 50 miles |
