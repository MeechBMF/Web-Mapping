from django.conf import settings
from django.contrib.gis.db import models as schema
from django.core.validators import MinValueValidator, MaxValueValidator

userInformation= settings.AUTH_USER_MODEL

class hazardType(schema.TextChoices):
    ROADWORKS = "roadworks", "Roadworks"
    FLOODING = "flooding", "Flooding"
    ICY_ROADS = "icy roads", "Icy roads"
    POTHOLE = "pothole", "Pothole"
    LIVESTOCK = "livestock", "Livestock"
    OTHER = "other", "Other"

class laneType(schema.TextChoices):
    SHARED_BUSWAY = "shared busway", "Shared busway"
    SHARED_LANE = "shared lane", "Shared lane"
    SHOULDER = "shoulder", "Shoulder"
    BIKE_LANE = "bike lane", "Bike lane"

class hazardReport(schema.Model):
    report_id = schema.AutoField(primary_key = True)
    user = schema.ForeignKey(userInformation, on_delete = schema.CASCADE)
    hazard_type = schema.CharField(max_length=20, choices = hazardType.choices, db_index = True)
    description = schema.TextField()
    severity_score = schema.PositiveSmallIntegerField(
        validators = [MinValueValidator(1), MaxValueValidator(3)], db_index = True
    )
    geom = schema.PointField(srid=4326, geography = True)
    created_at = schema.DateTimeField(auto_now_add = True)
    updated_at = schema.DateTimeField(auto_now = True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_hazard_type_display()} (severity {self.severity_score})"

class cycleWay(schema.Model):
    lane_id = schema.AutoField(primary_key = True)
    user = schema.ForeignKey(userInformation, on_delete = schema.CASCADE)
    lane_type = schema.CharField(max_length = 20, choices = laneType.choices, db_index = True)
    name = schema.CharField(max_length = 150)
    network = schema.CharField(max_length = 50, blank=True)
    geom = schema.LineStringField(srid = 4326, geography = True)
    distance = schema.PositiveSmallIntegerField(editable = False, default = 0)
    created_at = schema.DateTimeField(auto_now_add = True)
    updated_at = schema.DateTimeField(auto_now = True)

    def save(self, *args, **kwargs):
        if self.geom is not None:
            if self.geom.srid is None:
                self.geom.srid = 4326
            self.distance = round(self.geom.transform(2157, clone=True).length)
        super().save(*args, **kwargs)

class bikeParking(schema.Model):
    parking_id = schema.AutoField(primary_key = True)
    name = schema.CharField(max_length = 100, blank = True)
    geom = schema.PointField(srid = 4326, geography = True)
    access = schema.CharField(max_length = 50, blank = True)
    bicycle_parking = schema.CharField(max_length = 20, blank = True)
    covered = schema.BooleanField(default = False)
    indoor = schema.BooleanField(default = False)
    fee = schema.BooleanField(default = False)
    max_stay = schema.PositiveIntegerField(null = True, blank = True)
    surveillance = schema.BooleanField(default = True)

    def __str__(self):
        return self.name or f"Parking {self.parking_id}"

class repairFacility(schema.Model):
    repair_id = schema.AutoField(primary_key = True)
    name = schema.CharField(max_length = 100)
    geom = schema.PointField(srid = 4326, geography = True)
    bike_pump = schema.BooleanField(default = True)
    bike_chain = schema.BooleanField(default = True)
    opening_hours = schema.TimeField(null = True, blank = True)
    closing_hours = schema.TimeField(null = True, blank = True)

    class Meta:
        verbose_name_plural = "repair facilities"

    def __str__(self):
        return self.name