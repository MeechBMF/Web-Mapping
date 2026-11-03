from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import api

router = DefaultRouter()
router.register("hazards", api.HazardReportViewSet, basename="hazard")
router.register("lanes", api.CycleLaneViewSet, basename="lane")
router.register("parking", api.BikeParkingViewSet, basename="parking")
router.register("repair", api.RepairFacilityViewSet, basename="repair")

urlpatterns = [
    path("nearby/lanes/", api.NearbyLanesView.as_view()),
    path("nearby/parking/", api.NearbyParkingView.as_view()),
    path("nearby/repair/", api.NearbyRepairView.as_view()),
    path("within-polygon/", api.WithinPolygonView.as_view()),
    path("", include(router.urls)),
]