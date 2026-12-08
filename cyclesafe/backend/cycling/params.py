"""
Helpers that read and validate URL query parameters such as
``?bbox=-6.3,53.3,-6.2,53.4`` or ``?lat=53.34&lng=-6.26&radius=500``.

Any bad input raises DRF's ``ValidationError``, which DRF automatically turns
into a ``400 Bad Request`` with a helpful JSON message.
"""
from django.contrib.gis.geos import Point, Polygon
from rest_framework.exceptions import ValidationError


def parse_bbox(request, *, max_area_deg2: float, required: bool = True) -> Polygon | None:
    """
    Parse ``bbox=west,south,east,north`` (the format Leaflet's
    ``map.getBounds().toBBoxString()`` produces) into a Polygon.

    ``max_area_deg2`` stops a client asking for a whole country at once:
    the front end only requests detailed layers when zoomed in.
    """
    raw = request.query_params.get("bbox")
    if not raw:
        if required:
            raise ValidationError({"bbox": "Required: west,south,east,north"})
        return None
    try:
        west, south, east, north = (float(part) for part in raw.split(","))
    except ValueError:
        raise ValidationError({"bbox": "Expected four numbers: west,south,east,north"})
    if not (west < east and south < north):
        raise ValidationError({"bbox": "West must be < east and south < north"})
    if (east - west) * (north - south) > max_area_deg2:
        raise ValidationError({"bbox": "Area too large - zoom in on the map"})
    bbox = Polygon.from_bbox((west, south, east, north))
    bbox.srid = 4326
    return bbox


def parse_point(request) -> Point:
    """Parse ``lat`` and ``lng`` into a Point (x = longitude, y = latitude)."""
    lat = parse_number(request, "lat", minimum=-90, maximum=90)
    lng = parse_number(request, "lng", minimum=-180, maximum=180)
    return Point(lng, lat, srid=4326)


def parse_number(request, name, *, default=None, minimum=None, maximum=None, cast=float):
    raw = request.query_params.get(name)
    if raw in (None, ""):
        if default is None:
            raise ValidationError({name: "This parameter is required"})
        return default
    try:
        value = cast(raw)
    except ValueError:
        raise ValidationError({name: "Must be a number"})
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise ValidationError({name: f"Must be between {minimum} and {maximum}"})
    return value


def parse_choices(request, name, allowed) -> list[str]:
    """Parse a comma-separated list like ``kind=drinking_water,bicycle_shop``."""
    raw = request.query_params.get(name, "")
    values = [value for value in raw.split(",") if value]
    invalid = set(values) - set(allowed)
    if invalid:
        raise ValidationError({name: f"Unknown value(s): {', '.join(sorted(invalid))}"})
    return values
