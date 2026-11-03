from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer
from .models import bikeParking, cycleWay, hazardReport, repairFacility

class geoValidator:

    def validate_geom(self, geom):
        if geom.srid not in (None, 4326):
            raise serializers.ValidationError("Geometry must use WGS84")
        if not geom.valid:
            raise serializers.ValidationError(f"Invalid geometry: {geom.valid_reason}")
        xmin, ymin, xmax, ymax = geom.extent
        if not (-180 <= xmin and xmax <= 180 and -90 <= ymin and ymax <= 90):
            raise serializers.ValidationError("Coordinates out of range")
        return geom

class distanceMixin(serializers.Serializer):

    distance_m = serializers.SerializerMethodField()

    def get_distance_m(self, obj):
        d = getattr(obj, "distance_m", None)
        return round(d.m, 1) if d is not None else None

class hazardReportSerializer(geoValidator, distanceMixin, GeoFeatureModelSerializer):

    user = serializers.ReadOnlyField(source="user.username")
    hazard_type_label = serializers.CharField(source="get_hazard_type_display", read_only=True)

    class Meta:
        model = hazardReport
        geo_field = "geom"
        id_field = "report_id"
        fields = ("report_id", "user", "hazard_type", "hazard_type_label",
                  "description", "severity_score", "created_at", "updated_at", "distance_m")
        read_only_fields = ("created_at", "updated_at")

    def validate_severity_score(self, value):
        if not 1 <= value <= 3:
            raise serializers.ValidationError("Score must be 1, 2 or 3.")
        return value

class cycleWaySerializer(geoValidator, distanceMixin, GeoFeatureModelSerializer):

    user = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = cycleWay
        geo_field = "geom"
        id_field = "lane_id"
        fields = ("lane_id", "user", "name", "network", "distance", "lane_type",
                  "created_at", "updated_at", "distance_m")
        read_only_fields = ("distance", "created_at", "updated_at")
    
class bikeParkingSerializer(geoValidator, distanceMixin, GeoFeatureModelSerializer):

    class Meta:
        model = bikeParking
        geo_field = "geom"
        id_field = "parking_id"
        fields = ("parking_id", "name", "access", "bicycle_parking", "covered", "indoor",
                  "fee", "max_stay", "surveillance", "distance_m")

class repairFacilitySerializer(geoValidator, distanceMixin, GeoFeatureModelSerializer):

    class Meta:
        model = repairFacility
        geo_field = "geom"
        id_field = "repair_id"
        fields = ("repair_id", "name", "bike_pump", "bike_chain", "opening_hours",
                  "closing_hours", "distance_m")

class nearbyQuerySerializer(serializers.Serializer):

    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    radius = serializers.IntegerField(min_value=1, max_value=5000)