"""
legs — real driving distance and road-following geometry between two points.

The report draws the suggested route along the actual roads and shows how far each
day's drive is. Road geometry + distance come from a routing engine (OSRM); we
cache every leg to a committed JSON file so a route that's been computed once is
served offline and instantly forever after. If routing is unreachable and the leg
isn't cached, we fall back to a straight line with a distance estimate (great-circle
× a road-winding factor) and mark it `estimate`, so the report still works offline.

A "point" here is an (lat, lon) tuple in decimal degrees.
"""

import json
import math
import ssl
import threading
import urllib.request
from pathlib import Path

# A verified SSL context. The macOS framework Python ships without a usable CA
# bundle, so we point at certifi's; if certifi is missing, fall back to the
# default context (routing then fails closed to the offline estimate).
try:
    import certifi
    _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:  # noqa: BLE001
    _SSL_CTX = None

_HERE = Path(__file__).resolve().parent
_CACHE_PATH = _HERE.parent / "data" / "legs.json"
_OSRM = "https://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=simplified&geometries=geojson"
_ROAD_FACTOR = 1.3  # straight-line -> rough road distance, for the offline fallback
_TIMEOUT = 8

_lock = threading.Lock()
_cache: dict | None = None


def _load() -> dict:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_CACHE_PATH.read_text())
        except (OSError, ValueError):
            _cache = {}
    return _cache


def _save() -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(_cache, indent=0, sort_keys=True))
    except OSError:
        pass  # a read-only deploy just loses the write-through; routing still works


def _key(a, b) -> str:
    # Direction-independent: a leg and its reverse share one cache entry.
    p1 = f"{a[0]:.3f},{a[1]:.3f}"
    p2 = f"{b[0]:.3f},{b[1]:.3f}"
    return "|".join(sorted([p1, p2]))


def _haversine_km(a, b) -> float:
    r = 6371.0
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1])
    s = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(dlon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(s))


def _osrm(a, b) -> dict | None:
    url = _OSRM.format(lon1=a[1], lat1=a[0], lon2=b[1], lat2=b[0])
    try:
        with urllib.request.urlopen(url, timeout=_TIMEOUT, context=_SSL_CTX) as resp:
            data = json.loads(resp.read())
        if data.get("code") != "Ok" or not data.get("routes"):
            return None
        route = data["routes"][0]
        geom = [[lat, lon] for lon, lat in route["geometry"]["coordinates"]]
        return {"km": round(route["distance"] / 1000, 1), "geometry": geom, "source": "osrm"}
    except Exception:  # noqa: BLE001 — any network/parse failure -> fall back to estimate
        return None


def get_leg(a, b) -> dict:
    """Driving leg from a to b: {km, geometry:[[lat,lon]...], source}.

    Tries the cache, then OSRM (caching the result), then a straight-line estimate.
    Never raises.
    """
    cache = _load()
    key = _key(a, b)
    if key in cache:
        return {**cache[key], "source": "cache"}

    leg = _osrm(a, b)
    if leg is not None:
        with _lock:
            cache[key] = {"km": leg["km"], "geometry": leg["geometry"]}
            _save()
        return leg

    # Offline / unreachable: straight line + rough distance, not cached.
    return {"km": round(_haversine_km(a, b) * _ROAD_FACTOR, 1),
            "geometry": [list(a), list(b)], "source": "estimate"}


def build_route(points: list) -> dict:
    """Chain consecutive points into a driving route.

    Returns {legs:[{from_i,to_i,km,source}], geometry:[[lat,lon]...], total_km, estimated}
    where `geometry` is every leg joined end to end and `estimated` is True if any
    leg fell back to a straight-line estimate.
    """
    legs, geometry, total, estimated = [], [], 0.0, False
    for i in range(len(points) - 1):
        leg = get_leg(points[i], points[i + 1])
        legs.append({"from_i": i, "to_i": i + 1, "km": leg["km"], "source": leg["source"]})
        total += leg["km"]
        estimated = estimated or leg["source"] == "estimate"
        pts = leg["geometry"]
        geometry += pts if i == 0 else pts[1:]  # avoid duplicating the shared vertex
    return {"legs": legs, "geometry": geometry, "total_km": round(total), "estimated": estimated}
