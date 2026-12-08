"""
Serializers convert model instances to JSON (and validate incoming JSON).

``GeoFeatureModelSerializer`` from djangorestframework-gis outputs standard
GeoJSON ``Feature`` / ``FeatureCollection`` objects, which Leaflet's
``L.geoJSON()`` can draw with no extra conversion.
"""
from django.contrib.gis.geos import LineString, Point
from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from .models import Amenity, CycleLane, Hazard


class DistanceMixin(serializers.Serializer):
    """Adds ``distance_m`` when the queryset was annotated with ``distance``."""

    distance_m = serializers.SerializerMethodField()

    def get_distance_m(self, obj):
        distance = getattr(obj, "distance", None)
        return round(distance.m) if distance is not None else None


# ---------------------------------------------------------------------------
# Output (GeoJSON)
# ---------------------------------------------------------------------------
class CycleLaneSerializer(GeoFeatureModelSerializer):
    lane_type_label = serializers.CharField(source="get_lane_type_display", read_only=True)

    class Meta:
        model = CycleLane
        geo_field = "geom"
        fields = ["id", "osm_id", "name", "lane_type", "lane_type_label", "surface"]


class NearestLaneSerializer(DistanceMixin, CycleLaneSerializer):
    class Meta(CycleLaneSerializer.Meta):
        fields = CycleLaneSerializer.Meta.fields + ["distance_m"]


class HazardSerializer(DistanceMixin, GeoFeatureModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)
    lane_name = serializers.CharField(source="nearest_lane.name", read_only=True, default=None)

    class Meta:
        model = Hazard
        geo_field = "location"
        fields = [
            "id", "category", "category_label", "severity", "severity_label",
            "description", "confirmations", "dismissals", "resolved", "created_at", "expires_at",
            "nearest_lane", "lane_name", "distance_m",
        ]


class RouteHazardSerializer(HazardSerializer):
    """A hazard plus how far along the checked route it is."""

    distance_along_m = serializers.IntegerField(read_only=True)

    class Meta(HazardSerializer.Meta):
        fields = HazardSerializer.Meta.fields + ["distance_along_m"]


class AmenitySerializer(DistanceMixin, GeoFeatureModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = Amenity
        geo_field = "location"
        fields = ["id", "kind", "kind_label", "name", "tags", "distance_m"]


# ---------------------------------------------------------------------------
# Input (validation)
# ---------------------------------------------------------------------------
class HazardCreateSerializer(serializers.ModelSerializer):
    """
    What the app POSTs to report a hazard. Using plain ``lat``/``lng`` numbers
    keeps the front end simple; we build the PostGIS Point here.
    """

    lat = serializers.FloatField(min_value=-90, max_value=90, write_only=True)
    lng = serializers.FloatField(min_value=-180, max_value=180, write_only=True)

    class Meta:
        model = Hazard
        fields = ["category", "severity", "description", "lat", "lng"]

    def create(self, validated_data):
        lat = validated_data.pop("lat")
        lng = validated_data.pop("lng")
        # Note the order: Point(x, y) = Point(longitude, latitude).
        validated_data["location"] = Point(lng, lat, srid=4326)
        return super().create(validated_data)


class RouteCheckSerializer(serializers.Serializer):
    """A route as GeoJSON-style coordinates: [[lng, lat], [lng, lat], ...]."""

    MAX_POINTS = 300
    MAX_LENGTH_DEGREES = 1.0  # rough sanity cap (~70-110 km) before any maths

    coordinates = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        min_length=2,
        max_length=MAX_POINTS,
    )

    def validate_coordinates(self, coords):
        for lng, lat in coords:
            if not (-180 <= lng <= 180 and -90 <= lat <= 90):
                raise serializers.ValidationError("Coordinates must be [longitude, latitude].")
        return coords

    def validate(self, attrs):
        line = LineString(attrs["coordinates"], srid=4326)
        if line.length > self.MAX_LENGTH_DEGREES:
            raise serializers.ValidationError("Route is too long to check; keep it under ~50 km.")
        attrs["route"] = line
        return attrs
