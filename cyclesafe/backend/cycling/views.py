"""
REST API views.

Endpoint summary (all under /api/):

    GET  meta/                       choices (categories, lane types...) for the UI
    GET  health/                     is the API up, and how much data is loaded
    GET  lanes/?bbox=                cycle lanes in the visible map area (GeoJSON)
    GET  lanes/nearest/?lat=&lng=    the closest cycle lane to a point
    GET  hazards/?bbox=&category=    active hazards
    POST hazards/                    report a hazard
    GET  hazards/nearby/?lat=&lng=   hazards around a cyclist (used for geofencing)
    POST hazards/{id}/confirm/       "still there"
    POST hazards/{id}/dismiss/       "it's gone"
    GET  amenities/?bbox=&kind=      amenities in the visible map area
    GET  amenities/nearby/?lat=&lng= closest amenities, nearest first
    POST routes/check/               safety report for a drawn route

All spatial filtering happens in PostGIS through GeoDjango lookups
(``dwithin`` -> ST_DWithin, ``intersects`` -> ST_Intersects) and the
``Distance`` function (ST_Distance), so the spatial indexes do the work.
"""
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.measure import D
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Amenity, CycleLane, Hazard
from .params import parse_bbox, parse_choices, parse_number, parse_point
from .serializers import (
    AmenitySerializer,
    CycleLaneSerializer,
    HazardCreateSerializer,
    HazardSerializer,
    NearestLaneSerializer,
    RouteCheckSerializer,
    RouteHazardSerializer,
)
from .services.route_check import check_route

# Largest map area (in square degrees) each layer may request in one go.
# 0.06 deg2 is roughly 20 km x 13 km at Dublin's latitude.
MAX_LANE_BBOX = 0.06
MAX_AMENITY_BBOX = 0.06
MAX_HAZARD_BBOX = 2.0
MAX_LIST_RESULTS = 2000


def choices_payload(choices_class):
    return [{"value": value, "label": label} for value, label in choices_class.choices]


class MetaView(APIView):
    """Single source of truth for labels, so the front end never hard-codes them."""

    def get(self, request):
        return Response(
            {
                "hazard_categories": choices_payload(Hazard.Category),
                "hazard_severities": choices_payload(Hazard.Severity),
                "lane_types": choices_payload(CycleLane.LaneType),
                "amenity_kinds": choices_payload(Amenity.Kind),
            }
        )


class HealthView(APIView):
    def get(self, request):
        return Response(
            {
                "status": "ok",
                "lanes": CycleLane.objects.count(),
                "amenities": Amenity.objects.count(),
                "active_hazards": Hazard.objects.active().count(),
            }
        )


class CycleLaneViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CycleLaneSerializer
    queryset = CycleLane.objects.all()
    pagination_class = None  # bounded by the bbox instead

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list":
            bbox = parse_bbox(self.request, max_area_deg2=MAX_LANE_BBOX)
            queryset = queryset.filter(geom__intersects=bbox)
            lane_types = parse_choices(self.request, "lane_type", CycleLane.LaneType.values)
            if lane_types:
                queryset = queryset.filter(lane_type__in=lane_types)
            queryset = queryset[:MAX_LIST_RESULTS]
        return queryset

    @action(detail=False)
    def nearest(self, request):
        point = parse_point(request)
        radius = parse_number(request, "radius", default=500, minimum=1, maximum=5000)
        lane = CycleLane.objects.nearest_to(point, radius)
        if lane is None:
            raise NotFound(f"No cycle lane within {radius:.0f} m.")
        return Response(NearestLaneSerializer(lane).data)


class HazardViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Hazards can be created and voted on, but not edited or deleted by the
    public - moderation happens in the Django admin."""

    queryset = Hazard.objects.select_related("nearest_lane")
    serializer_class = HazardSerializer
    pagination_class = None

    def get_queryset(self):
        queryset = super().get_queryset().active()
        if self.action == "list":
            bbox = parse_bbox(self.request, max_area_deg2=MAX_HAZARD_BBOX, required=False)
            if bbox is not None:
                queryset = queryset.filter(location__intersects=bbox)
            categories = parse_choices(self.request, "category", Hazard.Category.values)
            if categories:
                queryset = queryset.filter(category__in=categories)
            queryset = queryset[:MAX_LIST_RESULTS]
        return queryset

    def get_serializer_class(self):
        return HazardCreateSerializer if self.action == "create" else HazardSerializer

    def get_throttles(self):
        # Rate-limit only the actions that write data.
        scopes = {"create": "reports", "confirm": "votes", "dismiss": "votes"}
        self.throttle_scope = scopes.get(self.action)
        return [ScopedRateThrottle()] if self.throttle_scope else []

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        hazard = serializer.save()
        # Reply with the full GeoJSON feature, not just the input fields.
        return Response(HazardSerializer(hazard).data, status=status.HTTP_201_CREATED)

    @action(detail=False)
    def nearby(self, request):
        """Used by Ride mode: hazards around the rider, nearest first."""
        point = parse_point(request)
        radius = parse_number(request, "radius", default=200, minimum=10, maximum=2000)
        hazards = Hazard.objects.select_related("nearest_lane").near(point, radius)[:50]
        return Response(HazardSerializer(hazards, many=True).data)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        hazard = self.get_object()
        hazard.confirm()
        return Response(HazardSerializer(hazard).data)

    @action(detail=True, methods=["post"])
    def dismiss(self, request, pk=None):
        hazard = self.get_object()
        hazard.dismiss()
        return Response(HazardSerializer(hazard).data)


class AmenityViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AmenitySerializer
    queryset = Amenity.objects.all()
    pagination_class = None

    def _filter_kinds(self, queryset):
        kinds = parse_choices(self.request, "kind", Amenity.Kind.values)
        return queryset.filter(kind__in=kinds) if kinds else queryset

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list":
            bbox = parse_bbox(self.request, max_area_deg2=MAX_AMENITY_BBOX)
            queryset = self._filter_kinds(queryset.filter(location__intersects=bbox))
            queryset = queryset[:MAX_LIST_RESULTS]
        return queryset

    @action(detail=False)
    def nearby(self, request):
        """The closest amenities to the user, e.g. "nearest bike pump"."""
        point = parse_point(request)
        radius = parse_number(request, "radius", default=1500, minimum=10, maximum=10000)
        limit = parse_number(request, "limit", default=20, minimum=1, maximum=50, cast=int)
        amenities = (
            self._filter_kinds(Amenity.objects.all())
            .filter(location__dwithin=(point, D(m=radius)))
            .annotate(distance=Distance("location", point))
            .order_by("distance")[:limit]
        )
        return Response(AmenitySerializer(amenities, many=True).data)


class RouteCheckView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "routes"

    def post(self, request):
        serializer = RouteCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = check_route(serializer.validated_data["route"])
        return Response(
            {
                "length_m": report.length_m,
                "lane_coverage_pct": report.lane_coverage_pct,
                "safety_score": report.safety_score,
                "grade": report.grade,
                "hazards": RouteHazardSerializer(report.hazards, many=True).data,
                "amenities": AmenitySerializer(report.amenities, many=True).data,
            }
        )
