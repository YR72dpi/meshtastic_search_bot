import requests
import os 
import math
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from opening_hours import OpeningHours

CITY = os.getenv("CITY", "Paris")
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
# The Nominatim usage policy requires an identifiable User-Agent
OSM_USER_AGENT = "meshtastic-search-bot/1.0 (you@example.com)"
TIMEZONE = ZoneInfo(os.getenv("TZ_NAME", "Europe/Paris"))

def _distance_m(lat1, lon1, lat2, lon2) -> float:
    """Distance in meters between two points (Haversine)."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _is_open(result: dict):
    """True/False based on the opening_hours tag, None if absent or unreadable."""
    hours = (result.get("extratags") or {}).get("opening_hours")
    if not hours:
        return None
    try:
        now = datetime.now(TIMEZONE).replace(tzinfo=None)
        return OpeningHours(hours).is_open(now)
    except Exception as e:
        print(f"[OSM] Unreadable opening_hours ({hours!r}): {e}", flush=True)
        return None


def _pick_best(results: list, position=None) -> tuple[dict, bool]:
    """Picks the best result: open (or unknown hours) first,
    then closest to the position if it is known.
    Returns (result, all_closed)."""
    for r in results:
        r["is_open"] = _is_open(r)
        if position:
            r["distance_m"] = round(
                _distance_m(position[0], position[1], float(r["lat"]), float(r["lon"]))
            )

    def rank(candidates):
        return min(candidates, key=lambda r: r["distance_m"]) if position else candidates[0]

    eligible = [r for r in results if r["is_open"] is not False]
    if eligible:
        return rank(eligible), False
    return rank(results), True


def _nominatim(params: dict) -> list:
    response = requests.get(
        NOMINATIM_URL,
        params={
            "format": "jsonv2",
            "extratags": 1,
            "addressdetails": 1,
            "accept-language": "fr",
            **params,
        },
        headers={"User-Agent": OSM_USER_AGENT},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def reverse_geocode(lat: float, lon: float) -> dict:
    """Reverse geocoding: returns the closest OSM place, {} on failure."""
    print("[BOT] Call: reverse_geocode", flush=True)

    try:
        response = requests.get(
            NOMINATIM_REVERSE_URL,
            params={
                "lat": lat,
                "lon": lon,
                "format": "jsonv2",
                "addressdetails": 1,
                "accept-language": "fr",
            },
            headers={"User-Agent": OSM_USER_AGENT},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        return {} if "error" in data else data
    except Exception as e:
        print(f"[OSM] Reverse error: {e}", flush=True)
        return {}


def search_place_data(name: str, position=None, radii_m=(100, 250, 500, 1000, 5000, 20000)) -> dict:
    print("[BOT] Call: search_place_data", flush=True)

    try:
        closed_fallback = {}
        if position:
            print("[search_place_data] With Position", flush=True)
            lat, lon = position
            for radius_m in radii_m:
                d_lat = radius_m / 111_320
                d_lon = radius_m / (111_320 * math.cos(math.radians(lat)))

                results = _nominatim({
                    "q": name,
                    "viewbox": f"{lon - d_lon},{lat + d_lat},{lon + d_lon},{lat - d_lat}",
                    "bounded": 1,   # actually restrict to the area
                    "limit": 10,
                })
                print(f"[OSM] radius {radius_m} m: {len(results)} result(s)", flush=True)

                if results:
                    best, all_closed = _pick_best(results, position)
                    if not all_closed:
                        return best
                    # everything is closed here: look further for an open place
                    if not closed_fallback:
                        closed_fallback = best

                time.sleep(1)  # Nominatim policy: max 1 request/second

            if closed_fallback:
                return closed_fallback

        # Fallback: no position, or nothing found nearby
        results = _nominatim({"q": f"{name}, {CITY}".strip(), "limit": 10})
        if not results:
            return {}
        return _pick_best(results)[0]

    except Exception as e:
        print(f"[OSM] Error: {e}", flush=True)
        return {}