"""
route_planner/serializers.py
Input validation serializers using DRF.
"""
from rest_framework import serializers


class RoutePlanRequestSerializer(serializers.Serializer):
    start_location = serializers.CharField(
        max_length=200,
        help_text="Starting location within the USA (e.g. 'New York, NY')",
    )
    end_location = serializers.CharField(
        max_length=200,
        help_text="Ending location within the USA (e.g. 'Los Angeles, CA')",
    )

    def validate_start_location(self, value: str) -> str:
        return value.strip()

    def validate_end_location(self, value: str) -> str:
        return value.strip()

    def validate(self, attrs):
        if attrs["start_location"].lower() == attrs["end_location"].lower():
            raise serializers.ValidationError(
                "start_location and end_location must be different."
            )
        return attrs


class FuelStopSerializer(serializers.Serializer):
    stop_number         = serializers.IntegerField()
    location            = serializers.CharField()
    name                = serializers.CharField()
    address             = serializers.CharField(allow_blank=True)
    lat                 = serializers.FloatField()
    lon                 = serializers.FloatField()
    price_per_gallon    = serializers.FloatField(allow_null=True)
    leg_distance_miles  = serializers.FloatField()
    gallons_filled      = serializers.FloatField()
    cost                = serializers.FloatField()


class CoordSerializer(serializers.Serializer):
    lat = serializers.FloatField()
    lon = serializers.FloatField()


class RoutePlanResponseSerializer(serializers.Serializer):
    start_location         = serializers.CharField()
    end_location           = serializers.CharField()
    start_coords           = CoordSerializer()
    end_coords             = CoordSerializer()
    total_distance_miles   = serializers.FloatField()
    vehicle                = serializers.DictField()
    fuel_stops             = FuelStopSerializer(many=True)
    total_gallons          = serializers.FloatField()
    total_fuel_cost        = serializers.FloatField()
    warnings               = serializers.ListField(child=serializers.CharField())
    route_geometry         = CoordSerializer(many=True)
