"""API routes. DRF's router generates the list/detail/action URLs for us."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AmenityViewSet, CycleLaneViewSet, HazardViewSet, HealthView, MetaView, RouteCheckView

router = DefaultRouter()
router.register("lanes", CycleLaneViewSet, basename="lane")
router.register("hazards", HazardViewSet, basename="hazard")
router.register("amenities", AmenityViewSet, basename="amenity")

urlpatterns = [
    path("meta/", MetaView.as_view(), name="meta"),
    path("health/", HealthView.as_view(), name="health"),
    path("routes/check/", RouteCheckView.as_view(), name="route-check"),
    path("", include(router.urls)),
]
