"""
Route safety check 

PostGIS does the *searching*: ``dwithin`` (ST_DWithin) uses the spatial
index to pick, out of thousands of rows, only the lanes/hazards/amenities
close to the route. 
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings
from django.contrib.gis.geos import GeometryCollection, LineString
from django.contrib.gis.measure import D

from cycling.models import ROUTE_AMENITY_KINDS, Amenity, CycleLane, Hazard

LANE_BUFFER_M = 15
HAZARD_BUFFER_M = 40
AMENITY_BUFFER_M = 150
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
    lane_zone = GeometryCollection(*buffers, srid=settings.PROJECTED_SRID).unary_union
    covered_m = route_m.intersection(lane_zone).length
    return min(1.0, covered_m / route_m.length)


def check_route(route: LineString) -> RouteReport:
    """Build a full safety report for ``route`` """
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
