"""
Tests for CycleSafe. Run them inside Docker with:

    docker compose exec web python manage.py test

Django creates a throw-away PostGIS test database, so these exercise the
real spatial queries. Distances used below, at Dublin's latitude:
0.0001 degrees of latitude ~ 11 m, 0.01 degrees of longitude ~ 665 m.
"""
from datetime import timedelta

from django.contrib.gis.geos import LineString, Point
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Amenity, CycleLane, Hazard
from .services.overpass import classify_lane
from .services.route_check import check_route

LANE_START = (-6.2600, 53.3400)
LANE_END = (-6.2500, 53.3400)


def make_lane(**kwargs):
    defaults = {
        "osm_id": 1,
        "name": "Test Street",
        "lane_type": CycleLane.LaneType.TRACK,
        "geom": LineString(LANE_START, LANE_END, srid=4326),
    }
    return CycleLane.objects.create(**{**defaults, **kwargs})


def make_hazard(lng, lat, **kwargs):
    defaults = {"category": Hazard.Category.POTHOLE, "location": Point(lng, lat, srid=4326)}
    return Hazard.objects.create(**{**defaults, **kwargs})


class LaneClassificationTests(SimpleTestCase):
    """Pure-Python tests: no database needed."""

    def test_dedicated_cycleway_is_a_track(self):
        self.assertEqual(classify_lane({"highway": "cycleway"}), CycleLane.LaneType.TRACK)

    def test_best_facility_on_either_side_wins(self):
        tags = {"highway": "primary", "cycleway:left": "share_busway", "cycleway:right": "lane"}
        self.assertEqual(classify_lane(tags), CycleLane.LaneType.LANE)

    def test_plain_road_is_ignored(self):
        self.assertIsNone(classify_lane({"highway": "residential"}))


class HazardModelTests(TestCase):
    def setUp(self):
        self.lane = make_lane()

    def test_hazard_snaps_to_lane_within_30m(self):
        hazard = make_hazard(-6.2550, 53.3401)  # ~11 m from the lane
        self.assertEqual(hazard.nearest_lane, self.lane)

    def test_hazard_far_from_lane_is_not_snapped(self):
        hazard = make_hazard(-6.2550, 53.3410)  # ~110 m away
        self.assertIsNone(hazard.nearest_lane)

    def test_expiry_depends_on_category(self):
        hazard = make_hazard(-6.2550, 53.3401, category=Hazard.Category.PARKED_CAR)
        self.assertAlmostEqual(
            (hazard.expires_at - timezone.now()).total_seconds(),
            timedelta(hours=4).total_seconds(),
            delta=60,
        )

    def test_expired_hazards_are_not_active(self):
        hazard = make_hazard(-6.2550, 53.3401, expires_at=timezone.now() - timedelta(minutes=1))
        self.assertNotIn(hazard, Hazard.objects.active())

    def test_three_dismissals_resolve_a_hazard(self):
        hazard = make_hazard(-6.2550, 53.3401)
        for _ in range(3):
            hazard.dismiss()
        self.assertTrue(hazard.resolved)

    def test_confirmations_protect_a_hazard(self):
        hazard = make_hazard(-6.2550, 53.3401)
        for _ in range(4):
            hazard.confirm()
        for _ in range(3):
            hazard.dismiss()
        self.assertFalse(hazard.resolved)


class RouteCheckTests(TestCase):
    def setUp(self):
        make_lane()

    def test_route_along_lane_has_full_coverage(self):
        report = check_route(LineString(LANE_START, LANE_END, srid=4326))
        self.assertGreater(report.lane_coverage_pct, 95)
        self.assertAlmostEqual(report.length_m, 665, delta=15)

    def test_route_away_from_lanes_has_no_coverage(self):
        report = check_route(LineString((-6.2600, 53.3500), (-6.2500, 53.3500), srid=4326))
        self.assertEqual(report.lane_coverage_pct, 0)
        self.assertEqual(report.grade, "E")

    def test_hazards_on_route_are_ordered_and_penalised(self):
        make_hazard(-6.2520, 53.3400, severity=3)  # near the end
        make_hazard(-6.2590, 53.3400, severity=1)  # near the start
        report = check_route(LineString(LANE_START, LANE_END, srid=4326))
        self.assertEqual([h.severity for h in report.hazards], [1, 3])
        self.assertLess(report.hazards[0].distance_along_m, report.hazards[1].distance_along_m)
        self.assertLess(report.safety_score, report.lane_coverage_pct)


class ApiTests(APITestCase):
    def setUp(self):
        make_lane()

    def test_lanes_require_a_bbox(self):
        self.assertEqual(self.client.get("/api/lanes/").status_code, 400)

    def test_lanes_in_bbox_are_geojson(self):
        response = self.client.get("/api/lanes/", {"bbox": "-6.27,53.33,-6.24,53.35"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["type"], "FeatureCollection")
        self.assertEqual(len(response.data["features"]), 1)

    def test_report_hazard(self):
        response = self.client.post(
            "/api/hazards/",
            {"category": "glass", "severity": 2, "lat": 53.3401, "lng": -6.2550},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["geometry"]["type"], "Point")
        self.assertEqual(response.data["properties"]["lane_name"], "Test Street")

    def test_report_rejects_bad_coordinates(self):
        response = self.client.post(
            "/api/hazards/", {"category": "glass", "lat": 123, "lng": 0}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_nearby_hazards_are_sorted_by_distance(self):
        far = make_hazard(-6.2550, 53.3410)
        near = make_hazard(-6.2550, 53.3402)
        response = self.client.get("/api/hazards/nearby/", {"lat": 53.3400, "lng": -6.2550, "radius": 500})
        ids = [feature["id"] for feature in response.data["features"]]
        self.assertEqual(ids, [near.id, far.id])

    def test_nearest_amenity_first(self):
        for osm_id, lat in ((1, 53.3500), (2, 53.3410)):
            Amenity.objects.create(
                osm_type="node", osm_id=osm_id, kind=Amenity.Kind.WATER,
                location=Point(-6.2550, lat, srid=4326),
            )
        response = self.client.get(
            "/api/amenities/nearby/", {"lat": 53.3400, "lng": -6.2550, "kind": "drinking_water"}
        )
        distances = [f["properties"]["distance_m"] for f in response.data["features"]]
        self.assertEqual(distances, sorted(distances))
        self.assertEqual(len(distances), 2)

    def test_route_check_endpoint(self):
        response = self.client.post(
            "/api/routes/check/", {"coordinates": [list(LANE_START), list(LANE_END)]}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(response.data["grade"], "ABCDE")
