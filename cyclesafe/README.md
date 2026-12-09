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

```bash
cp .env.example .env          
docker compose up -d --build  
docker compose logs -f web    
```

Open **http://localhost** (the app) and **http://localhost/admin** (log in with the superuser from `.env`).

The first start downloads Dublin's data from OpenStreetMap, which can take a minute or two. To re-import or choose another area:

```bash
docker compose exec web python manage.py import_osm
docker compose exec web python manage.py import_osm --bbox=-6.30,53.32,-6.22,53.36 --only=lanes # run to manually get ammenties on map
```

```bash
docker compose exec web python manage.py test           
docker compose exec web python manage.py createsuperuser
docker compose exec db psql -U cyclesafe cyclesafe       
docker compose down        
docker compose down -v     
```

Front-end files are mounted into Caddy, so edits to `frontend/` show up on refresh. If the old version still appears, bump `VERSION` in `sw.js` or use DevTools → Application → "Update on reload".

```
