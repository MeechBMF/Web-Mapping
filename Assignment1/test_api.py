"""
Smoke test for the spatial API. Needs no packages (plain Python 3).

    python test_api.py                       # uses http://localhost:8080
    python test_api.py http://localhost:8080

Expects the Dublin data from:  python manage.py seed_data
"""
import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
CLICK = "lat=53.3472&lng=-6.2592"   # O'Connell Bridge

passed = failed = 0


def get(path):
    try:
        with urllib.request.urlopen(f"{BASE}{path}", timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:          # connection refused, reset, etc.
        return None, str(e)


def check(label, ok, detail=""):
    global passed, failed
    passed += ok
    failed += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   -> {detail}" if detail and not ok else ""))


def count(label, path, expected):
    status, data = get(path)
    if status != 200 or not isinstance(data, dict):
        return check(label, False, f"HTTP {status} {data if status is None else ''}")
    n = len(data.get("features", []))
    check(f"{label}  (expected {expected}, got {n})", n == expected, f"got {n}")


print("\nNearby queries")
count("parking, default radius 500 m", f"/api/nearby/parking/?{CLICK}", 2)
count("parking, radius 1500 m", f"/api/nearby/parking/?{CLICK}&radius=1500", 4)
count("parking, radius 5000 m", f"/api/nearby/parking/?{CLICK}&radius=5000", 5)
count("repair, default radius 1000 m", f"/api/nearby/repair/?{CLICK}", 1)
count("repair, radius 2000 m", f"/api/nearby/repair/?{CLICK}&radius=2000", 3)
count("lanes, default radius 500 m", f"/api/nearby/lanes/?{CLICK}", 2)

print("\nDistances and ordering")
s, d = get(f"/api/nearby/parking/?{CLICK}&radius=1500")
if s == 200:
    dist = [f["properties"].get("distance_m") for f in d["features"]]
    check("every result has distance_m", all(x is not None for x in dist), str(dist))
    check("results sorted nearest first", dist == sorted(dist), str(dist))
    check("nearest parking is 150-300 m away", 150 <= (dist[0] or 0) <= 300, str(dist))
else:
    check("parking distances", False, f"HTTP {s}")

print("\nHazard filters")
count("type=pothole", "/api/hazards/?type=pothole", 2)
count("type=pothole & severity=2", "/api/hazards/?type=pothole&severity=2", 1)
count("severity=3", "/api/hazards/?severity=3", 1)
count("type=livestock & severity=3 (must be empty)", "/api/hazards/?type=livestock&severity=3", 0)
count("bbox around the quays", "/api/hazards/?bbox=-6.28,53.34,-6.25,53.35", 3)

print("\nHazards on a lane")
s, lanes = get("/api/lanes/")
lane_id = None
if s == 200:
    for f in lanes["features"]:
        if "Liffey" in f["properties"]["name"]:
            lane_id = f.get("id") or f["properties"].get("lane_id")
    check("Liffey lane found", lane_id is not None)
    if lane_id is not None:
        count("hazards on Liffey lane", f"/api/lanes/{lane_id}/hazards/", 2)
        liffey = next(f for f in lanes["features"] if "Liffey" in f["properties"]["name"])
        check("lane length computed (> 0 m)", (liffey["properties"].get("distance") or 0) > 0,
              str(liffey["properties"].get("distance")))
else:
    check("lane list", False, f"HTTP {s}")

print("\nValidation and security")
s, _ = get(f"/api/nearby/parking/?lat=999&lng=-6.2592")
check("lat=999 rejected with 400", s == 400, f"HTTP {s}")
s, _ = get(f"/api/nearby/parking/?lat=abc&lng=-6.2592")
check("lat=abc rejected with 400", s == 400, f"HTTP {s}")
s, _ = get(f"/api/nearby/parking/?lat=53.3472")
check("missing lng rejected with 400", s == 400, f"HTTP {s}")
s, _ = get(f"/api/nearby/parking/?{CLICK}&radius=999999")
check("huge radius rejected with 400", s == 400, f"HTTP {s}")

req = urllib.request.Request(f"{BASE}/api/hazards/", data=b"{}", method="POST",
                             headers={"Content-Type": "application/json"})
try:
    urllib.request.urlopen(req, timeout=10)
    code = 200
except urllib.error.HTTPError as e:
    code = e.code
check("anonymous POST to /api/hazards/ blocked (401/403)", code in (401, 403), f"HTTP {code}")

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)