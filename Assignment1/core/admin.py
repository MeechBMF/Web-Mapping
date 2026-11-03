from django.contrib import admin

from django.contrib.gis import admin
from .models import bikeParking, cycleWay, hazardReport, repairFacility


@admin.register(bikeParking)
class BikeParkingAdmin(admin.GISModelAdmin):
    
    list_display = ("parking_id", "name", "covered", "fee")


@admin.register(repairFacility)
class RepairFacilityAdmin(admin.GISModelAdmin):

    list_display = ("repair_id", "name", "bike_pump", "bike_chain")


@admin.register(cycleWay)
class CycleWayAdmin(admin.GISModelAdmin):

    list_display = ("lane_id", "name", "lane_type", "distance", "user")


@admin.register(hazardReport)
class HazardReportAdmin(admin.GISModelAdmin):

    list_display = ("report_id", "hazard_type", "severity_score", "user", "created_at")
