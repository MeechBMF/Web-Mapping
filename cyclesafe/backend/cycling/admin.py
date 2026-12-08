"""
Django admin: the companion moderation website (/admin/).

``GISModelAdmin`` shows each geometry on an OpenStreetMap map widget, so an
admin can see - and drag - exactly where a hazard was reported.
"""
from datetime import timedelta

from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin
from django.utils import timezone

from .models import Amenity, CycleLane, Hazard

MAP_WIDGET_ATTRS = {"default_lat": 53.3498, "default_lon": -6.2603, "default_zoom": 12}


@admin.register(Hazard)
class HazardAdmin(GISModelAdmin):
    gis_widget_kwargs = {"attrs": MAP_WIDGET_ATTRS}
    list_display = ("id", "category", "severity", "nearest_lane", "confirmations",
                    "dismissals", "resolved", "is_active", "created_at", "expires_at")
    list_filter = ("category", "severity", "resolved", "created_at")
    search_fields = ("description",)
    readonly_fields = ("created_at", "confirmations", "dismissals")
    autocomplete_fields = ("nearest_lane",)
    actions = ("mark_resolved", "extend_one_week")

    @admin.display(boolean=True, description="Active")
    def is_active(self, obj):
        return not obj.resolved and obj.expires_at > timezone.now()

    @admin.action(description="Mark selected hazards as resolved")
    def mark_resolved(self, request, queryset):
        updated = queryset.update(resolved=True)
        self.message_user(request, f"{updated} hazard(s) resolved.")

    @admin.action(description="Keep selected hazards for another week")
    def extend_one_week(self, request, queryset):
        updated = queryset.update(expires_at=timezone.now() + timedelta(days=7), resolved=False)
        self.message_user(request, f"{updated} hazard(s) extended.")


@admin.register(CycleLane)
class CycleLaneAdmin(GISModelAdmin):
    gis_widget_kwargs = {"attrs": MAP_WIDGET_ATTRS}
    list_display = ("__str__", "lane_type", "surface", "osm_id", "updated_at")
    list_filter = ("lane_type",)
    search_fields = ("name", "osm_id")


@admin.register(Amenity)
class AmenityAdmin(GISModelAdmin):
    gis_widget_kwargs = {"attrs": MAP_WIDGET_ATTRS}
    list_display = ("__str__", "kind", "osm_type", "osm_id")
    list_filter = ("kind",)
    search_fields = ("name", "osm_id")
