Description and features:
Cycle Crazy stores spatial data in a PostgreSQL/PostGIS database and exposes it through a GeoJSON API. The Leaflet map front end draws the data and lets users search around any point they click.

Functionality without logining:
1. Click-to-search: click anywhere on the map to find cycle lanes, bike parking and repair shops within a radius of that point.
2. Adjustable radius: a slider from 100m to 5km.
3. Hazard map: hazard reports appear as dots coloured by severity.
4. Filters: filter hazards by type and severity.
5. Map layers: switch between the OpenStreetMap and CyclOSM (cycling) backgrounds, and show or hide lanes, hazards, parking and repair shops.
6. Zoom and pan with the mouse.
7. Legend explaining colours and icons.
8. Responsive layout for desktop and mobile screens.

Functionality when logged in:
1. Register, log in and log out.
2. Report a hazard by clicking its location, choosing a type and severity and adding a description.
3. Create hazard reports and cycle lanes: users can edit and delete only their own hazard reports and cycle lanes.

Backend:
1. Spatial queries using PostGIS and GiST spatial indexes.
2. Server-side validation of coordinates, geometry and severity.
3. Lane length computed on the server.
4. Clear error responses.

AI USE:
1:
def save(self, *args, **kwargs):
        if self.geom is not None:
            if self.geom.srid is None:
                self.geom.srid = 4326
            self.distance = round(self.geom.transform(2157, clone=True).length)
        super().save(*args, **kwargs)
2: And some vaildation help from ai
3: test api was generated with ai
4: Dockerfiles helped with ai