# CycleSafe 🚲

A location-based Progressive Web App for cyclists:

- **Cycle lane map**: Dublin's segregated tracks, painted lanes, bus lanes and greenways from OpenStreetMap, colour-coded by how protected they are.
- **Hazard reports**: cyclists report potholes, glass, cars parked in lanes, flooding and more. Reports are automatically linked to the nearest cycle lane, expire on their own (a parked car after 4 hours, a pothole after 60 days), and are verified by the crowd ("still there" / "it's gone").
- **Amenities**: bike parking, repair stations, bike shops, bike share, drinking water and air pumps, with "Near me" search sorted by real distance.
- **Route safety check**: draw a planned route and get a safety grade (A–E), the % of the route on cycle infrastructure, every hazard along the way (and how far in), and useful stops nearby.
- **Ride mode (geofencing)**: while riding, the app watches your GPS and warns you about hazards within 150 m with a banner, vibration and a spoken alert, keeping the screen awake.
- **Works offline**: the app shell, recently viewed map tiles and API data are cached, and hazard reports made without signal are queued and sent automatically when you reconnect.
- **Admin website**: moderate reports on a map at `/admin/`.

## Architecture

```
 Phone / browser (PWA: Leaflet + Bootstrap, vanilla ES modules, service worker)
        │  HTTPS
        ▼
 ┌──────────── Docker Compose (one cloud VM) ─────────────────────────────┐
 │  caddy  ── static PWA files                                            │
 │    │      ── /api/*, /admin/*, /static/*  ──►  web: Django + DRF       │
 │    │                                            (Gunicorn)             │
 │    │                                               │ GeoDjango ORM     │
 │    │                                               ▼                   │
 │    │                                            db: PostgreSQL+PostGIS │
 └────┴──────────────────────────────────────────────────────────────────┘
                    import_osm command ──► OpenStreetMap Overpass API
```

| Layer | Technology | Where |
|---|---|---|
| Database | PostgreSQL 16 + PostGIS 3.4 (geography columns, GiST indexes) | `docker-compose.yml` (`db`) |
| Middle tier | Django 5.2, Django REST Framework, djangorestframework-gis | `backend/` |
| Front end | PWA, Leaflet 1.9 + OpenStreetMap, Bootstrap 5 | `frontend/` |
| External API | OpenStreetMap Overpass | `backend/cycling/services/overpass.py` |
| Deployment | Docker Compose, Caddy (automatic HTTPS), any cloud VM | `docker-compose.yml`, `caddy/` |

### Spatial features used

| Feature | PostGIS / GeoDjango |
|---|---|
| Lanes / hazards / amenities in the visible map area | `intersects` → `ST_Intersects` (GiST index) |
| Snap a new hazard to its cycle lane | `dwithin` → `ST_DWithin` + `Distance` → `ST_Distance` |
| Hazards near a rider (geofence), amenities near me | `ST_DWithin` on `geography` (metres) ordered by `ST_Distance` |
| Route: hazards and amenities along it | `ST_DWithin(route_line, point, 40 m)` |
| Route: % on cycle lanes | GEOS `ST_Buffer` / union / intersection in Irish Grid (EPSG:2157) |
| Route: distance of each hazard along the route | GEOS `project` (linear referencing) |

## Project structure

```
cyclesafe/
├── docker-compose.yml        # db + web + caddy
├── .env.example              # copy to .env
├── caddy/Caddyfile           # reverse proxy + HTTPS
├── backend/                  # Django project
│   ├── Dockerfile, entrypoint.sh, requirements.txt
│   ├── config/               # settings, root URLs, WSGI
│   └── cycling/              # the app
│       ├── models.py         # CycleLane, Hazard, Amenity (+ query helpers)
│       ├── serializers.py    # GeoJSON output, input validation
│       ├── views.py          # REST API endpoints
│       ├── params.py         # query-string parsing (bbox, lat/lng...)
│       ├── admin.py          # moderation site with maps
│       ├── services/
│       │   ├── overpass.py   # OpenStreetMap download + tag classification
│       │   └── route_check.py# route safety analysis
│       ├── management/commands/import_osm.py
│       ├── migrations/
│       └── tests.py
└── frontend/                 # the PWA (served by Caddy)
    ├── index.html, manifest.webmanifest, sw.js
    ├── css/app.css
    └── js/
        ├── app.js            # entry point - wires everything together
        ├── api.js, config.js, map.js, theme.js, ui.js
        ├── layers/           # lanes, hazards, amenities
        └── features/         # report (+ offline queue), nearby, route, ride
```

## Run it locally

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
cp .env.example .env          # then edit the passwords in .env
docker compose up -d --build  # first build takes a few minutes
docker compose logs -f web    # watch: migrations, OSM import, "Starting Gunicorn"
```

Open **http://localhost** (the app) and **http://localhost/admin** (log in with the superuser from `.env`).

The first start downloads Dublin's data from OpenStreetMap, which can take a minute or two. To re-import or choose another area:

```bash
docker compose exec web python manage.py import_osm
docker compose exec web python manage.py import_osm --bbox=-6.30,53.32,-6.22,53.36 --only=lanes
```

### Useful commands

```bash
docker compose exec web python manage.py test           # run the test suite
docker compose exec web python manage.py createsuperuser
docker compose exec db psql -U cyclesafe cyclesafe       # SQL shell (try: \d cycling_hazard)
docker compose down        # stop (data is kept)
docker compose down -v     # stop AND delete the database
```

Front-end files are mounted into Caddy, so edits to `frontend/` show up on refresh. If the old version still appears, bump `VERSION` in `sw.js` or use DevTools → Application → "Update on reload".

## API

All endpoints are under `/api/`. Browse them at `http://localhost/api/`.

| Method | URL | Purpose |
|---|---|---|
| GET | `meta/` | Labels for categories, lane types, amenity kinds |
| GET | `health/` | Status and row counts |
| GET | `lanes/?bbox=w,s,e,n[&lane_type=track,lane]` | Lanes in an area (GeoJSON) |
| GET | `lanes/nearest/?lat=&lng=[&radius=]` | Closest lane to a point |
| GET | `hazards/[?bbox=&category=]` | Active hazards |
| POST | `hazards/` `{category, severity, description, lat, lng}` | Report a hazard |
| GET | `hazards/nearby/?lat=&lng=&radius=` | Hazards near a point, nearest first |
| POST | `hazards/{id}/confirm/` · `hazards/{id}/dismiss/` | Crowd verification |
| GET | `amenities/?bbox=[&kind=]` | Amenities in an area |
| GET | `amenities/nearby/?lat=&lng=[&kind=&radius=&limit=]` | Closest amenities |
| POST | `routes/check/` `{coordinates: [[lng,lat], ...]}` | Route safety report |

Writes are rate-limited (30 reports/hour per IP) to discourage spam.

## Deploy to the cloud (Azure for Students example)

1. **Create a VM**: Ubuntu 24.04, size B2s, region North Europe. Under *Networking*, allow inbound ports **22, 80, 443**.
2. **Give it a DNS name**: VM → *Overview* → *DNS name* → set e.g. `cyclesafe-yourname` → you get `cyclesafe-yourname.northeurope.cloudapp.azure.com`.
3. **Install Docker** (SSH in):
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER && exit   # log back in afterwards
   ```
4. **Get the code and configure it**:
   ```bash
   git clone https://github.com/<you>/cyclesafe.git && cd cyclesafe
   cp .env.example .env && nano .env
   ```
   Set `DJANGO_DEBUG=0`, a new `DJANGO_SECRET_KEY`, strong passwords, and:
   ```
   SITE_ADDRESS=cyclesafe-yourname.northeurope.cloudapp.azure.com
   DJANGO_ALLOWED_HOSTS=cyclesafe-yourname.northeurope.cloudapp.azure.com
   DJANGO_CSRF_TRUSTED_ORIGINS=https://cyclesafe-yourname.northeurope.cloudapp.azure.com
   ```
5. **Start it**: `docker compose up -d --build`. Caddy obtains the HTTPS certificate automatically within a minute.
6. Open `https://cyclesafe-yourname.northeurope.cloudapp.azure.com` on your phone → browser menu → **Install app / Add to Home screen**.

HTTPS is required: phones only allow geolocation and service workers on secure origins (`localhost` is the only exception).

## Android app with Cordova (optional extra)

The PWA can be wrapped as an APK without code changes:

```bash
npm install -g cordova
cordova create cyclesafe-app ie.tud.cyclesafe CycleSafe && cd cyclesafe-app
rm -rf www && cp -r ../frontend www          # reuse the PWA as-is
cordova platform add android
cordova plugin add cordova-plugin-geolocation
cordova build android                         # APK in platforms/android/app/build/outputs/apk/
```

Before building, set `API_BASE` in `www/js/config.js` to your deployed `https://…` URL, and add the Cordova origin (`https://localhost`) to `CORS_ALLOWED_ORIGINS` in the server's `.env`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `entrypoint.sh: not found` | The file has Windows line endings. In VS Code, click "CRLF" in the status bar → "LF" → save → rebuild. |
| `db` won't start on an M1/M2 Mac | Uncomment `platform: linux/amd64` in `docker-compose.yml`. |
| Map shows but no lanes | Zoom in (lanes appear at zoom 13+) and check `http://localhost/api/health/`. If `lanes` is 0, run `import_osm`. |
| OSM import fails / times out | Overpass is busy. Wait a minute and retry, or try a smaller `--bbox`. |
| Location doesn't work on phone | Use the HTTPS cloud URL, not `http://<ip>`. |
| Admin login gives CSRF error | Add the exact site origin (with `https://`) to `DJANGO_CSRF_TRUSTED_ORIGINS`. |

## Credits

Map data © OpenStreetMap contributors (ODbL). Map tiles by OpenStreetMap. Icons: Bootstrap Icons.
