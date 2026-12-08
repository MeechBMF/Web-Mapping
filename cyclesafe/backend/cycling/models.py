"""
Database models for CycleSafe.

Three tables, each with a spatial column:

* CycleLane  - LineString geometries imported from OpenStreetMap
* Hazard     - Point geometries reported by cyclists (crowd-sourced)
* Amenity    - Point geometries for bike parking, repair stands, water etc.

Design note - geometry vs geography
-----------------------------------
All spatial fields use ``geography=True``. With the plain *geometry* type,
PostGIS measures in the units of the coordinate system - for lat/lng that
means *degrees*, which are useless for "within 200 m". The *geography* type
measures on the curved surface of the Earth in *metres*, so queries such as
``filter(location__dwithin=(point, D(m=200)))`` read exactly like the
question we are asking. GeoDjango also creates a GiST spatial index on every
spatial field by default (``spatial_index=True``), which is what makes those
queries fast.
"""
from datetime import timedelta

from django.contrib.gis.db import models
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db.models import F, Q
from django.db.models.functions import Greatest
from django.utils import timezone


# ---------------------------------------------------------------------------
# Cycle lanes
# ---------------------------------------------------------------------------
class CycleLaneQuerySet(models.QuerySet):
    def nearest_to(self, point: Point, max_distance_m: float):
        """
        Return the closest lane to ``point`` (or None) within ``max_distance_m``.

        ``dwithin`` first narrows the search using the spatial index
        (PostGIS ST_DWithin), then we sort only those few candidates by their
        exact distance. The returned lane carries a ``distance`` attribute.
        """
        return (
            self.filter(geom__dwithin=(point, D(m=max_distance_m)))
            .annotate(distance=Distance("geom", point))
            .order_by("distance")
            .first()
        )


class CycleLane(models.Model):
    class LaneType(models.TextChoices):
        TRACK = "track", "Segregated cycle track"
        LANE = "lane", "Painted cycle lane"
        SHARED = "shared", "Shared / bus lane"
        PATH = "path", "Shared off-road path"

    osm_id = models.BigIntegerField(unique=True, help_text="OpenStreetMap way id")
    name = models.CharField(max_length=200, blank=True)
    lane_type = models.CharField(max_length=10, choices=LaneType.choices)
    surface = models.CharField(max_length=50, blank=True)
    geom = models.LineStringField(geography=True, srid=4326)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CycleLaneQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name or f"{self.get_lane_type_display()} (OSM {self.osm_id})"


# ---------------------------------------------------------------------------
# Hazards
# ---------------------------------------------------------------------------
class HazardQuerySet(models.QuerySet):
    def active(self):
        """Hazards that are neither resolved nor expired."""
        return self.filter(resolved=False, expires_at__gt=timezone.now())

    def near(self, point: Point, radius_m: float):
        """Active hazards within ``radius_m`` of ``point``, nearest first."""
        return (
            self.active()
            .filter(location__dwithin=(point, D(m=radius_m)))
            .annotate(distance=Distance("location", point))
            .order_by("distance")
        )


class Hazard(models.Model):
    class Category(models.TextChoices):
        POTHOLE = "pothole", "Pothole / bad surface"
        GLASS = "glass", "Broken glass / debris"
        PARKED_CAR = "parked_car", "Vehicle parked in lane"
        OBSTRUCTION = "obstruction", "Obstruction"
        FLOODING = "flooding", "Flooding / ice"
        ROADWORKS = "roadworks", "Roadworks"
        JUNCTION = "junction", "Dangerous junction"
        OTHER = "other", "Other"

    class Severity(models.IntegerChoices):
        LOW = 1, "Minor"
        MEDIUM = 2, "Moderate"
        HIGH = 3, "Severe"

    # Different hazards stay relevant for different lengths of time: a car
    # parked in a lane is gone in hours, a pothole can last for months.
    LIFETIMES = {
        Category.POTHOLE: timedelta(days=60),
        Category.GLASS: timedelta(days=3),
        Category.PARKED_CAR: timedelta(hours=4),
        Category.OBSTRUCTION: timedelta(days=2),
        Category.FLOODING: timedelta(days=2),
        Category.ROADWORKS: timedelta(days=21),
        Category.JUNCTION: timedelta(days=365),
        Category.OTHER: timedelta(days=7),
    }
    # How far from a lane a report can be and still be linked to it.
    LANE_SNAP_DISTANCE_M = 30
    # Number of "it's gone" votes (that outnumber confirmations) to resolve it.
    DISMISSALS_TO_RESOLVE = 3

    category = models.CharField(max_length=20, choices=Category.choices)
    severity = models.PositiveSmallIntegerField(choices=Severity.choices, default=Severity.MEDIUM)
    description = models.TextField(blank=True, max_length=500)
    location = models.PointField(geography=True, srid=4326)
    nearest_lane = models.ForeignKey(
        CycleLane,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hazards",
        help_text="Filled in automatically: the cycle lane this hazard is on, if any.",
    )
    confirmations = models.PositiveIntegerField(default=0)
    dismissals = models.PositiveIntegerField(default=0)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(blank=True, help_text="Left blank, it is set from the category.")

    objects = HazardQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["resolved", "expires_at"], name="hazard_active_idx")]

    def __str__(self):
        return f"{self.get_category_display()} #{self.pk}"

    @property
    def lifetime(self) -> timedelta:
        return self.LIFETIMES.get(self.category, timedelta(days=7))

    def save(self, *args, **kwargs):
        # Work out the expiry date and the lane the hazard sits on, once,
        # when it is first created.
        if self._state.adding:
            if self.expires_at is None:
                self.expires_at = timezone.now() + self.lifetime
            if self.nearest_lane_id is None:
                self.nearest_lane = CycleLane.objects.nearest_to(
                    self.location, self.LANE_SNAP_DISTANCE_M
                )
        super().save(*args, **kwargs)

    # -- crowd-sourced verification ----------------------------------------
    # F() expressions make the database do "+1" itself, so two people voting
    # at the same moment can't overwrite each other's vote (a race condition).

    def confirm(self):
        """Someone saw it too: count the vote and extend its life."""
        renewed_expiry = timezone.now() + self.lifetime
        Hazard.objects.filter(pk=self.pk).update(
            confirmations=F("confirmations") + 1,
            expires_at=Greatest(F("expires_at"), renewed_expiry),
        )
        self.refresh_from_db()

    def dismiss(self):
        """Someone says it's gone: resolve it once enough people agree."""
        Hazard.objects.filter(pk=self.pk).update(dismissals=F("dismissals") + 1)
        Hazard.objects.filter(
            Q(pk=self.pk)
            & Q(dismissals__gte=self.DISMISSALS_TO_RESOLVE)
            & Q(dismissals__gt=F("confirmations"))
        ).update(resolved=True)
        self.refresh_from_db()


# ---------------------------------------------------------------------------
# Amenities
# ---------------------------------------------------------------------------
class Amenity(models.Model):
    class Kind(models.TextChoices):
        PARKING = "bicycle_parking", "Bike parking"
        REPAIR = "bicycle_repair_station", "Repair station"
        SHOP = "bicycle_shop", "Bike shop"
        RENTAL = "bicycle_rental", "Bike share / rental"
        WATER = "drinking_water", "Drinking water"
        AIR = "compressed_air", "Air pump"

    osm_type = models.CharField(max_length=8)  # node / way / relation
    osm_id = models.BigIntegerField()
    kind = models.CharField(max_length=30, choices=Kind.choices, db_index=True)
    name = models.CharField(max_length=200, blank=True)
    tags = models.JSONField(default=dict, blank=True, help_text="Raw OpenStreetMap tags")
    location = models.PointField(geography=True, srid=4326)

    class Meta:
        verbose_name_plural = "amenities"
        ordering = ["kind", "name"]
        constraints = [
            # Node 123 and way 123 are different OSM objects, so the pair is unique.
            models.UniqueConstraint(fields=["osm_type", "osm_id"], name="unique_osm_element"),
        ]

    def __str__(self):
        return self.name or self.get_kind_display()


# Kinds that are useful to know about along a planned route.
ROUTE_AMENITY_KINDS = [
    Amenity.Kind.REPAIR,
    Amenity.Kind.WATER,
    Amenity.Kind.AIR,
    Amenity.Kind.SHOP,
]
