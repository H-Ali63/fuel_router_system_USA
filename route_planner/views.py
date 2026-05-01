"""
route_planner/views.py

Thin views — all business logic lives in services.
"""
import logging

from rest_framework         import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views    import APIView

from route_planner.serializers          import RoutePlanRequestSerializer
from route_planner.services.route_plan_service import plan_route, RoutePlanError

logger = logging.getLogger(__name__)


class RoutePlanView(APIView):
    """
    POST /api/route/plan/

    Body:
        {
            "start_location": "Chicago, IL",
            "end_location":   "Los Angeles, CA"
        }
    """

    def post(self, request: Request) -> Response:
        # ── 1. Validate input ─────────────────────────────────────────────────
        serializer = RoutePlanRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid input.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated = serializer.validated_data

        # ── 2. Plan route ─────────────────────────────────────────────────────
        try:
            result = plan_route(
                start_location=validated["start_location"],
                end_location=validated["end_location"],
            )
        except RoutePlanError as exc:
            logger.warning("RoutePlanError: %s", exc)
            return Response(
                {"error": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        except Exception as exc:
            logger.exception("Unexpected error during route planning")
            return Response(
                {"error": "An unexpected error occurred. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # ── 3. Return result ──────────────────────────────────────────────────
        return Response(result, status=status.HTTP_200_OK)
