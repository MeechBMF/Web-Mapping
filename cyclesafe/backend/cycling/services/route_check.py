"""
Route safety check - the "innovation" feature.

Given a route the cyclist has drawn on the map, we answer:

1. How long is it?
2. What percentage of it runs on (or right beside) cycle infrastructure?
3. Which active hazards lie on it, and how far along the route is each one?
4. Which useful amenities (water, repair stands, pumps, shops) are nearby?
5. An overall 0-100 safety score with a letter grade.

How the work is split between PostGIS and Python
------------------------------------------------
PostGIS does the *searching*: ``dwithin`` (ST_DWithin) uses the spatial
index to pick, out of thousands of rows, only the lanes/hazards/amenities
close to the route. That is the expensive part and the database is built
for it.

GEOS (the geometry engine Django ships with - the same C library PostGIS
uses internally) then does the *measuring* on those few results:
buffering the nearby lanes (ST_Buffer), intersecting them with the route
and measuring lengths. To measure in metres we first re-project from
lat/lng (SRID 4326) into Irish Transverse Mercator (SRID 2157).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings
from django.contrib.gis.geos import GeometryCollection, LineString
from django.contrib.gis.measure import D

from cycling.models import ROUTE_AMENITY_KINDS, Amenity, CycleLane, Hazard

# A route point closer than this to a lane counts as "on the lane".
# 15 m allows for GPS/drawing error and for lanes mapped as separate ways
# running beside the road centreline.
LANE_BUFFER_M = 15
# Hazards this close to the route are reported as "on your route".
HAZARD_BUFFER_M = 40
# Amenities this close to the route are worth a small detour.
AMENITY_BUFFER_M = 150
# Each point of hazard severity costs this many score points (max penalty 40).
HAZARD_PENALTY_PER_SEVERITY = 5
MAX_HAZARD_PENALTY = 40


@dataclass
class RouteReport:
    length_m: float
    lane_coverage_pct: float
    safety_score: int
    grade: str
    hazards: list[Hazard] = field(default_factory=list)
    amenities: list[Amenity] = field(default_factory=list)


def _grade(score: int) -> str:
    for threshold, letter in ((85, "A"), (70, "B"), (55, "C"), (40, "D")):
        if score >= threshold:
            return letter
    return "E"


def lane_coverage_ratio(route: LineString, route_m: LineString) -> float:
    """Fraction (0-1) of the route that is within LANE_BUFFER_M of a cycle lane."""
    nearby_lanes = CycleLane.objects.filter(geom__dwithin=(route, D(m=LANE_BUFFER_M)))
    buffers = [
        lane.geom.transform(settings.PROJECTED_SRID, clone=True).buffer(LANE_BUFFER_M)
        for lane in nearby_lanes
    ]
    if not buffers or route_m.length == 0:
        return 0.0
    # Merge all lane buffers into one shape, then keep only the part of the
    # route that falls inside it.
    lane_zone = GeometryCollection(*buffers, srid=settings.PROJECTED_SRID).unary_union
    covered_m = route_m.intersection(lane_zone).length
    return min(1.0, covered_m / route_m.length)


def check_route(route: LineString) -> RouteReport:
    """Build a full safety report for ``route`` (a LineString in SRID 4326)."""
    route_m = route.transform(settings.PROJECTED_SRID, clone=True)
    coverage = lane_coverage_ratio(route, route_m)

    # Hazards on the route, ordered by how far along the route they are.
    hazards = list(
        Hazard.objects.active().filter(location__dwithin=(route, D(m=HAZARD_BUFFER_M)))
    )
    for hazard in hazards:
        hazard_m = hazard.location.transform(settings.PROJECTED_SRID, clone=True)
        hazard.distance_along_m = round(route_m.project(hazard_m))
    hazards.sort(key=lambda h: h.distance_along_m)

    amenities = list(
        Amenity.objects.filter(
            kind__in=ROUTE_AMENITY_KINDS,
            location__dwithin=(route, D(m=AMENITY_BUFFER_M)),
        )[:50]
    )

    penalty = min(MAX_HAZARD_PENALTY, sum(h.severity for h in hazards) * HAZARD_PENALTY_PER_SEVERITY)
    score = max(0, round(coverage * 100) - penalty)

    return RouteReport(
        length_m=round(route_m.length),
        lane_coverage_pct=round(coverage * 100, 1),
        safety_score=score,
        grade=_grade(score),
        hazards=hazards,
        amenities=amenities,
    )
