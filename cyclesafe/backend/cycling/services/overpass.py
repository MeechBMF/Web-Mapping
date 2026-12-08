"""
Client for the OpenStreetMap Overpass API.

Overpass is a read-only query service for OSM data. We use it to download
cycle lanes and cycling amenities for an area *once* (via the ``import_osm``
management command) and store them in PostGIS. The app then serves
everything from our own database, which is fast and keeps working even if
Overpass is busy on demo day.

Bounding boxes in this project are always ``(west, south, east, north)``,
the same order as GeoJSON and Leaflet's ``toBBoxString()``. Overpass expects
``(south, west, north, east)``, so we convert in exactly one place:
:func:`_overpass_bbox`.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import requests
from django.conf import settings
from django.contrib.gis.geos import LineString, Point

from cycling.models import Amenity, CycleLane

logger = logging.getLogger(__name__)

BBox = tuple[float, float, float, float]  # west, south, east, north

USER_AGENT = "CycleSafe student project (Django/PostGIS)"
REQUEST_TIMEOUT_S = 200


def _overpass_bbox(bbox: BBox) -> str:
    west, south, east, north = bbox
    return f"{south},{west},{north},{east}"


def _run_query(query: str) -> list[dict]:
    """POST an Overpass QL query and return its list of elements."""
    logger.info("Querying Overpass (%s)", settings.OVERPASS_URL)
    response = requests.post(
        settings.OVERPASS_URL,
        data={"data": query},
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT_S,
    )
    response.raise_for_status()
    return response.json().get("elements", [])


# ---------------------------------------------------------------------------
# Cycle lanes
# ---------------------------------------------------------------------------
LANE_QUERY = """
[out:json][timeout:180];
(
  way["highway"="cycleway"]({bbox});
  way["highway"~"^(path|footway|bridleway)$"]["bicycle"="designated"]({bbox});
  way["cycleway"~"^(lane|track|opposite_lane|opposite_track|share_busway|shared_lane)$"]({bbox});
  way["cycleway:both"~"^(lane|track|share_busway|shared_lane)$"]({bbox});
  way["cycleway:left"~"^(lane|track|share_busway|shared_lane)$"]({bbox});
  way["cycleway:right"~"^(lane|track|share_busway|shared_lane)$"]({bbox});
);
out tags geom;
"""

# OSM ``cycleway=*`` values mapped to our simpler categories.
_CYCLEWAY_VALUE_TO_TYPE = {
    "track": CycleLane.LaneType.TRACK,
    "opposite_track": CycleLane.LaneType.TRACK,
    "lane": CycleLane.LaneType.LANE,
    "opposite_lane": CycleLane.LaneType.LANE,
    "share_busway": CycleLane.LaneType.SHARED,
    "shared_lane": CycleLane.LaneType.SHARED,
}


def classify_lane(tags: dict) -> str | None:
    """Turn a messy set of OSM tags into one of our four lane types."""
    highway = tags.get("highway")
    if highway == "cycleway":
        return CycleLane.LaneType.TRACK
    if highway in {"path", "footway", "bridleway"}:
        return CycleLane.LaneType.PATH

    # A road with cycling infrastructure on it: take the best facility
    # found on any side (a track beats a lane beats a shared bus lane).
    found = {
        _CYCLEWAY_VALUE_TO_TYPE.get(tags.get(key))
        for key in ("cycleway", "cycleway:both", "cycleway:left", "cycleway:right")
    }
    for lane_type in (CycleLane.LaneType.TRACK, CycleLane.LaneType.LANE, CycleLane.LaneType.SHARED):
        if lane_type in found:
            return lane_type
    return None


def fetch_cycle_lanes(bbox: BBox) -> list[CycleLane]:
    """Download cycle lanes in ``bbox`` as unsaved CycleLane objects."""
    elements = _run_query(LANE_QUERY.format(bbox=_overpass_bbox(bbox)))
    lanes: dict[int, CycleLane] = {}  # keyed by OSM id to drop duplicates
    for element in elements:
        geometry = element.get("geometry") or []
        lane_type = classify_lane(element.get("tags", {}))
        if element.get("type") != "way" or len(geometry) < 2 or lane_type is None:
            continue
        tags = element.get("tags", {})
        lanes[element["id"]] = CycleLane(
            osm_id=element["id"],
            name=tags.get("name", "")[:200],
            lane_type=lane_type,
            surface=tags.get("surface", "")[:50],
            geom=LineString([(node["lon"], node["lat"]) for node in geometry], srid=4326),
        )
    return list(lanes.values())


# ---------------------------------------------------------------------------
# Amenities
# ---------------------------------------------------------------------------
AMENITY_QUERY = """
[out:json][timeout:180];
(
  nwr["amenity"="bicycle_parking"]({bbox});
  nwr["amenity"="bicycle_repair_station"]({bbox});
  nwr["amenity"="bicycle_rental"]({bbox});
  nwr["amenity"="drinking_water"]({bbox});
  nwr["amenity"="compressed_air"]({bbox});
  nwr["shop"="bicycle"]({bbox});
);
out tags center;
"""


def classify_amenity(tags: dict) -> str | None:
    if tags.get("shop") == "bicycle":
        return Amenity.Kind.SHOP
    amenity = tags.get("amenity")
    return amenity if amenity in Amenity.Kind.values else None


@dataclass
class _LatLng:
    lat: float
    lon: float


def _element_position(element: dict) -> _LatLng | None:
    """Nodes have lat/lon; ways and relations come with a computed centre."""
    if "lat" in element:
        return _LatLng(element["lat"], element["lon"])
    if "center" in element:
        return _LatLng(element["center"]["lat"], element["center"]["lon"])
    return None


def fetch_amenities(bbox: BBox) -> list[Amenity]:
    """Download cycling amenities in ``bbox`` as unsaved Amenity objects."""
    elements = _run_query(AMENITY_QUERY.format(bbox=_overpass_bbox(bbox)))
    amenities: dict[tuple[str, int], Amenity] = {}
    for element in elements:
        tags = element.get("tags", {})
        kind = classify_amenity(tags)
        position = _element_position(element)
        if kind is None or position is None:
            continue
        key = (element["type"], element["id"])
        amenities[key] = Amenity(
            osm_type=element["type"],
            osm_id=element["id"],
            kind=kind,
            name=(tags.get("name") or tags.get("operator") or "")[:200],
            tags=tags,
            location=Point(position.lon, position.lat, srid=4326),
        )
    return list(amenities.values())
