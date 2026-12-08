"""
Management command: download cycle lanes and amenities from OpenStreetMap.

Usage (inside the web container):

    python manage.py import_osm                      # default area (Dublin)
    python manage.py import_osm --bbox=-6.3,53.3,-6.2,53.4
    python manage.py import_osm --only=amenities
    python manage.py import_osm --if-empty           # skip if data already loaded

Re-running is safe: ``bulk_create(update_conflicts=True)`` performs an
"upsert" (INSERT ... ON CONFLICT DO UPDATE), so existing rows are updated
instead of duplicated - in a handful of queries rather than one per row.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cycling.models import Amenity, CycleLane
from cycling.services import overpass


def parse_bbox_arg(value: str) -> overpass.BBox:
    try:
        west, south, east, north = (float(part) for part in value.split(","))
    except ValueError:
        raise CommandError("--bbox must be west,south,east,north")
    return west, south, east, north


class Command(BaseCommand):
    help = "Import cycle lanes and cycling amenities from OpenStreetMap (Overpass API)."

    def add_arguments(self, parser):
        parser.add_argument("--bbox", default=settings.DEFAULT_IMPORT_BBOX,
                            help="west,south,east,north (default: %(default)s)")
        parser.add_argument("--only", choices=["lanes", "amenities"],
                            help="Import just one dataset")
        parser.add_argument("--if-empty", action="store_true",
                            help="Do nothing if lanes are already loaded")

    def handle(self, *args, **options):
        if options["if_empty"] and CycleLane.objects.exists():
            self.stdout.write("Data already loaded - skipping import.")
            return

        bbox = parse_bbox_arg(options["bbox"])
        if options["only"] in (None, "lanes"):
            self.import_lanes(bbox)
        if options["only"] in (None, "amenities"):
            self.import_amenities(bbox)

    @transaction.atomic
    def import_lanes(self, bbox):
        self.stdout.write("Downloading cycle lanes...")
        lanes = overpass.fetch_cycle_lanes(bbox)
        CycleLane.objects.bulk_create(
            lanes,
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["osm_id"],
            update_fields=["name", "lane_type", "surface", "geom", "updated_at"],
        )
        self.stdout.write(self.style.SUCCESS(f"Imported {len(lanes)} cycle lanes."))

    @transaction.atomic
    def import_amenities(self, bbox):
        self.stdout.write("Downloading amenities...")
        amenities = overpass.fetch_amenities(bbox)
        Amenity.objects.bulk_create(
            amenities,
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["osm_type", "osm_id"],
            update_fields=["kind", "name", "tags", "location"],
        )
        self.stdout.write(self.style.SUCCESS(f"Imported {len(amenities)} amenities."))
