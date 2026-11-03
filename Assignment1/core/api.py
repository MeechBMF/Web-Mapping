from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point, Polygon
from django.contrib.gis.measure import D
from django.db import DatabaseError
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import bikeParking, cycleWay, hazardReport, repairFacility
from .serializers import (
    bikeParkingSerializer, cycleWaySerializer, hazardReportSerializer,
    nearbyQuerySerializer, repairFacilitySerializer
)

class IsOwnerOrReadOnly(permissions.BasePermission):

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or obj.user_id == request.user.id

class NearbyView(APIView):

    model = None
    serializer_class = None
    default_radius = 500
    limit = 50

    def get(self, request):
        params = nearbyQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        point = Point(params.validated_data["lng"], params.validated_data["lat"], srid=4326)
        radius = params.validated_data.get("radius", self.default_radius)
        
        try:
            qs = (self.model.objects
                  .filter(geom__dwithin=(point, D(m=radius)))        
                  .annotate(distance_m=Distance("geom", point))
                  .order_by("distance_m")[:self.limit])
            data = self.serializer_class(qs, many=True, context={"request": request}).data
        except DatabaseError:
            return Response({"detail": "Database temporarily unavailable."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(data)

class NearbyLanesView(NearbyView):

    model, serializer_class, default_radius = cycleWay, cycleWaySerializer, 500

class NearbyParkingView(NearbyView):

    model, serializer_class, default_radius = bikeParking, bikeParkingSerializer, 500

class NearbyRepairView(NearbyView):

    model, serializer_class, default_radius = repairFacility, repairFacilitySerializer, 1000

class WithinPolygonView(APIView):
    
    def get(self, request):
        bbox_str = request.query_params.get("bbox")
        if not bbox_str:
            raise ValidationError({"bbox": "Required. Format: minLng,minLat,maxLng,maxLat"})
        try:
            bbox_list = [float(v) for v in bbox_str.split(",")]
            if len(bbox_list) != 4:
                raise ValueError
            boundary = Polygon.from_bbox(bbox_list)
            boundary.srid = 4326
        except (ValueError, TypeError):
            raise ValidationError({"bbox": "Use 4 comma-separated numbers: minLng,minLat,maxLng,maxLat."})

        try:
            qs = bikeParking.objects.filter(geom__within=boundary)
            data = bikeParkingSerializer(qs, many=True, context={"request": request}).data
        except DatabaseError:
            return Response({"detail": "Database temporarily unavailable."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(data)

class OwnedModelViewSet(viewsets.ModelViewSet):

    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(user=self.request.user) 

class HazardReportViewSet(OwnedModelViewSet):

    queryset = hazardReport.objects.select_related("user")
    serializer_class = hazardReportSerializer

    def get_queryset(self):

        qs = super().get_queryset()
        q = self.request.query_params
        if q.get("type"):
            qs = qs.filter(hazard_type=q["type"])
        if q.get("severity"):
            qs = qs.filter(severity_score=q["severity"])
        
        bbox = q.get("bbox")
        if bbox:
            try:
                bbox_list = [float(v) for v in bbox.split(",")]
                if len(bbox_list) == 4:
                    poly = Polygon.from_bbox(bbox_list)
                    poly.srid = 4326
                    qs = qs.filter(geom__within=poly)
            except (ValueError, TypeError):
                pass
        return qs

class CycleLaneViewSet(OwnedModelViewSet):

    queryset = cycleWay.objects.select_related("user")
    serializer_class = cycleWaySerializer

    @action(detail=True, methods=["get"])
    def hazards(self, request, pk=None):
        lane = self.get_object()
        near = hazardReport.objects.filter(geom__dwithin=(lane.geom, D(m=10)))
        return Response(hazardReportSerializer(near, many=True, context={"request": request}).data)

class BikeParkingViewSet(OwnedModelViewSet):

    queryset = bikeParking.objects.all()
    serializer_class = bikeParkingSerializer

class RepairFacilityViewSet(OwnedModelViewSet):
    
    queryset = repairFacility.objects.all()
    serializer_class = repairFacilitySerializer