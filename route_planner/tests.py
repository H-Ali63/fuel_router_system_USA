from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.test import APIClient


class RoutePlanViewTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_validation_errors_return_400_without_auth_app(self):
        response = self.client.post(
            "/api/route/plan/",
            {"start_location": "Chicago, IL"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "Invalid input.")

    @patch("route_planner.views.plan_route")
    def test_valid_request_returns_route_plan_without_auth_app(self, mock_plan_route):
        mock_plan_route.return_value = {
            "start_location": "Chicago, IL",
            "end_location": "Los Angeles, CA",
            "start_coords": {"lat": 41.8781, "lon": -87.6298},
            "end_coords": {"lat": 34.0522, "lon": -118.2437},
            "total_distance_miles": 2017.4,
            "vehicle": {"max_range_miles": 500, "mpg": 10, "tank_gallons": 50},
            "fuel_stops": [],
            "total_gallons": 201.74,
            "total_fuel_cost": 0.0,
            "warnings": [],
            "route_geometry": [],
        }

        response = self.client.post(
            "/api/route/plan/",
            {
                "start_location": "Chicago, IL",
                "end_location": "Los Angeles, CA",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_distance_miles"], 2017.4)
        mock_plan_route.assert_called_once_with(
            start_location="Chicago, IL",
            end_location="Los Angeles, CA",
        )
