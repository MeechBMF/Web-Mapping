# Initial schema for CycleSafe.
# Creates the three spatial tables. GeoDjango adds a GiST spatial index to
# each geography column automatically (spatial_index defaults to True).
import django.contrib.gis.db.models.fields
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="CycleLane",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("osm_id", models.BigIntegerField(help_text="OpenStreetMap way id", unique=True)),
                ("name", models.CharField(blank=True, max_length=200)),
                (
                    "lane_type",
                    models.CharField(
                        choices=[
                            ("track", "Segregated cycle track"),
                            ("lane", "Painted cycle lane"),
                            ("shared", "Shared / bus lane"),
                            ("path", "Shared off-road path"),
                        ],
                        max_length=10,
                    ),
                ),
                ("surface", models.CharField(blank=True, max_length=50)),
                ("geom", django.contrib.gis.db.models.fields.LineStringField(geography=True, srid=4326)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Amenity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("osm_type", models.CharField(max_length=8)),
                ("osm_id", models.BigIntegerField()),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("bicycle_parking", "Bike parking"),
                            ("bicycle_repair_station", "Repair station"),
                            ("bicycle_shop", "Bike shop"),
                            ("bicycle_rental", "Bike share / rental"),
                            ("drinking_water", "Drinking water"),
                            ("compressed_air", "Air pump"),
                        ],
                        db_index=True,
                        max_length=30,
                    ),
                ),
                ("name", models.CharField(blank=True, max_length=200)),
                ("tags", models.JSONField(blank=True, default=dict, help_text="Raw OpenStreetMap tags")),
                ("location", django.contrib.gis.db.models.fields.PointField(geography=True, srid=4326)),
            ],
            options={
                "verbose_name_plural": "amenities",
                "ordering": ["kind", "name"],
                "constraints": [
                    models.UniqueConstraint(fields=("osm_type", "osm_id"), name="unique_osm_element"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Hazard",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("pothole", "Pothole / bad surface"),
                            ("glass", "Broken glass / debris"),
                            ("parked_car", "Vehicle parked in lane"),
                            ("obstruction", "Obstruction"),
                            ("flooding", "Flooding / ice"),
                            ("roadworks", "Roadworks"),
                            ("junction", "Dangerous junction"),
                            ("other", "Other"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "severity",
                    models.PositiveSmallIntegerField(
                        choices=[(1, "Minor"), (2, "Moderate"), (3, "Severe")], default=2
                    ),
                ),
                ("description", models.TextField(blank=True, max_length=500)),
                ("location", django.contrib.gis.db.models.fields.PointField(geography=True, srid=4326)),
                ("confirmations", models.PositiveIntegerField(default=0)),
                ("dismissals", models.PositiveIntegerField(default=0)),
                ("resolved", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "expires_at",
                    models.DateTimeField(blank=True, help_text="Left blank, it is set from the category."),
                ),
                (
                    "nearest_lane",
                    models.ForeignKey(
                        blank=True,
                        help_text="Filled in automatically: the cycle lane this hazard is on, if any.",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="hazards",
                        to="cycling.cyclelane",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["resolved", "expires_at"], name="hazard_active_idx")],
            },
        ),
    ]
