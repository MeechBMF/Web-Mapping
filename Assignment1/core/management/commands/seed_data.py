from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, Point
from django.core.management.base import BaseCommand, CommandError
from core.models import bikeParking, cycleWay, hazardReport, repairFacility

TAG = "[TEST]"


def pt(lng, lat):
    return Point(lng, lat, srid=4326)


def line(*coords):
    return LineString(*coords, srid=4326)


PARKING = [
    ("O'Connell St stands", -6.2605, 53.3490, "stands", False, False, False, None, True),
    ("Temple Bar stands", -6.2635, 53.3455, "stands", False, False, False, None, False),
    ("Connolly Station lockers", -6.2500, 53.3510, "lockers", True, True, True, 48, True),
    ("Grand Canal Dock stands", -6.2395, 53.3445, "stands", False, False, False, None, False),
    ("Phoenix Park shelter", -6.3300, 53.3560, "shelter", True, False, False, 24, False),
]

REPAIR = [
    ("Temple Bar Cycles", -6.2660, 53.3450, True, True, "09:00", "18:00"),
    ("Docklands Bike Hub", -6.2400, 53.3470, True, False, "10:00", "16:00"),
    ("Stoneybatter Bike Fix", -6.2800, 53.3510, False, True, "08:30", "17:30"),
    ("Clontarf Cycle Works", -6.2000, 53.3650, True, True, "09:00", "19:00"),
]

LANES = [
    ("Liffey Quays Cycle Track", "bike lane", "Dublin City",
     [(-6.2790, 53.3475), (-6.2700, 53.3474), (-6.2600, 53.3476), (-6.2480, 53.3480)]),
    ("Pearse Street Cycle Lane", "bike lane", "Dublin City",
     [(-6.2640, 53.3440), (-6.2570, 53.3448), (-6.2480, 53.3455)]),
    ("Grand Canal Greenway", "shared lane", "Grand Canal",
     [(-6.2900, 53.3330), (-6.2700, 53.3320), (-6.2500, 53.3315)]),
    ("Clontarf Seafront Path", "shared busway", "Dublin Coast",
     [(-6.2150, 53.3620), (-6.2000, 53.3640)]),
]

HAZARDS = [
    ("Deep pothole on quays", "pothole", 2, -6.2700, 53.3474),
    ("Flooding on quays", "flooding", 3, -6.2600, 53.3476),
    ("Roadworks, Pearse Street", "roadworks", 2, -6.2570, 53.3448),
    ("Icy patch, Clontarf", "icy roads", 1, -6.2100, 53.3700),
    ("Livestock near Phoenix Park", "livestock", 1, -6.3500, 53.3600),
    ("Pothole, Drumcondra Road", "pothole", 1, -6.2592, 53.3700),
]


class Command(BaseCommand):
    help = "Create or --clear [TEST] data around central Dublin."

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="Delete the [TEST] data instead.")

    def handle(self, *args, **opts):
        if opts["clear"]:
            n = 0
            for qs in (bikeParking.objects.filter(name__startswith=TAG),
                       repairFacility.objects.filter(name__startswith=TAG),
                       cycleWay.objects.filter(name__startswith=TAG),
                       hazardReport.objects.filter(description__startswith=TAG)):
                n += qs.delete()[0]
            self.stdout.write(self.style.SUCCESS(f"Deleted {n} test rows."))
            return

        user = get_user_model().objects.filter(is_superuser=True).first()
        if user is None:
            raise CommandError("No superuser found. Run: python manage.py createsuperuser")

        created = 0
        for name, lng, lat, kind, covered, indoor, fee, stay, surv in PARKING:
            _, new = bikeParking.objects.get_or_create(
                name=f"{TAG} {name}",
                defaults=dict(geom=pt(lng, lat), access="public", bicycle_parking=kind,
                              covered=covered, indoor=indoor, fee=fee, max_stay=stay,
                              surveillance=surv))
            created += new

        for name, lng, lat, pump, chain, opens, closes in REPAIR:
            _, new = repairFacility.objects.get_or_create(
                name=f"{TAG} {name}",
                defaults=dict(geom=pt(lng, lat), bike_pump=pump, bike_chain=chain,
                              opening_hours=opens, closing_hours=closes))
            created += new

        for name, ltype, network, coords in LANES:
            if not cycleWay.objects.filter(name=f"{TAG} {name}").exists():
                cycleWay.objects.create(name=f"{TAG} {name}", lane_type=ltype, network=network,
                                        geom=line(*coords), user=user)
                created += 1

        for desc, htype, sev, lng, lat in HAZARDS:
            _, new = hazardReport.objects.get_or_create(
                description=f"{TAG} {desc}",
                defaults=dict(hazard_type=htype, severity_score=sev, geom=pt(lng, lat), user=user))
            created += new

        self.stdout.write(self.style.SUCCESS(f"Created {created} new test rows (user: {user.username})."))