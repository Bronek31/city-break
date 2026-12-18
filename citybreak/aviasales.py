"""Direct flights of airlines other than Ryanair (Wizz Air, LOT, Norwegian...) from the
Travelpayouts / Aviasales Data API.

Prices come from Aviasales users' searches of the last days (a cache), so they can be stale;
trips built from them carry price_source="cache" until `live.py` confirms them.
Needs TRAVELPAYOUTS_TOKEN in the environment (a GitHub Actions secret); without it this is skipped.
Reference data (airports, cities, countries, airlines) is public and needs no token.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from .ryanair import Fare

URL = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
DATA = "https://api.travelpayouts.com/data/{lang}/{name}.json"
HOME_TZ = ZoneInfo("Europe/Warsaw")
SKIP_AIRLINES = {"FR", "RK", "RR", "AL", "LW"}  # Ryanair group (incl. Buzz, Malta Air, Lauda) is scanned live


def token() -> str | None:
    return os.environ.get("TRAVELPAYOUTS_TOKEN") or None


def reference(s: requests.Session) -> dict:
    """Airports, Polish city/country names and airline names, keyed by IATA code."""
    def get(lang, name):
        r = s.get(DATA.format(lang=lang, name=name), timeout=60)
        r.raise_for_status()
        return r.json()
    return {
        "airports": {a["code"]: a for a in get("en", "airports") if a.get("iata_type") == "airport"},
        "cities": {c["code"]: c for c in get("pl", "cities")},
        "countries": {c["code"]: c["name"] for c in get("pl", "countries")},
        "airlines": {a["code"]: a.get("name") or a["code"] for a in get("en", "airlines")},
    }


def months(windows) -> list[tuple[str, str]]:
    """(departure month, return month) pairs covering every window, incl. windows that
    cross a month end (New Year, May long weekend)."""
    out = []
    for w in windows:
        pair = ((w.first_free - timedelta(days=1)).strftime("%Y-%m"), w.last_free.strftime("%Y-%m"))
        for p in {pair, (pair[0], pair[0]), (pair[1], pair[1])}:
            if p not in out:
                out.append(p)
    return sorted(out)


def fetch(origin: str, month: tuple[str, str], s: requests.Session, dest: str | None = None,
          direct: bool = True) -> list[dict]:
    p = dict(origin=origin, departure_at=month[0], return_at=month[1], direct="true" if direct else "false",
             one_way="false", sorting="price", currency="pln", limit=1000)
    if dest:
        p["destination"] = dest
    r = s.get(URL, timeout=30, params=p, headers={"X-Access-Token": token(), "Accept-Encoding": "gzip"})
    time.sleep(0.3)
    r.raise_for_status()
    return r.json().get("data", [])


def dest_airport(x: dict, ref: dict) -> dict | None:
    """The API gives a city code (LON, MIL); pick the airport it named, or the city's only one."""
    code = x.get("destination_airport")
    if code in ref["airports"]:
        return ref["airports"][code]
    same_city = [a for a in ref["airports"].values()
                 if a.get("city_code") == x.get("destination") and a.get("flightable")]
    return same_city[0] if len(same_city) == 1 else None


def to_fare(x: dict, ref: dict, adults: int, max_stops: int = 0, max_travel_min: int = 0) -> Fare | None:
    """One cached round trip -> Fare with local times at each airport, total price for `adults`.
    Flights with changes pass only within `max_stops` and `max_travel_min` each way."""
    stops = max(x.get("transfers") or 0, x.get("return_transfers") or 0)
    if x.get("airline") in SKIP_AIRLINES and not stops:
        return None
    if stops > max_stops or (stops and max(x.get("duration_to") or 0, x.get("duration_back") or 0) > max_travel_min):
        return None
    if not (x.get("return_at") and x.get("duration_to") and x.get("duration_back")):
        return None
    ap = dest_airport(x, ref)
    if not ap or not ap.get("time_zone"):
        return None
    tz = ZoneInfo(ap["time_zone"])
    out_dep = datetime.fromisoformat(x["departure_at"])
    in_dep = datetime.fromisoformat(x["return_at"])
    out_arr = (out_dep + timedelta(minutes=x["duration_to"])).astimezone(tz)
    in_arr = (in_dep + timedelta(minutes=x["duration_back"])).astimezone(HOME_TZ)
    city = ref["cities"].get(ap.get("city_code"), {})
    half = round(x["price"] * adults / 2, 2)  # the API prices one passenger, round trip
    num = str(x.get("flight_number") or "")
    return Fare(
        carrier=ref["airlines"].get(x["airline"], x["airline"]),
        origin=x.get("origin_airport") or x["origin"], dest=ap["code"],
        city=city.get("name") or ap["name"], country=ref["countries"].get(ap.get("country_code"), ""),
        out_dep=out_dep.astimezone(HOME_TZ).replace(tzinfo=None),
        out_arr=out_arr.replace(tzinfo=None),
        in_dep=in_dep.astimezone(tz).replace(tzinfo=None),
        in_arr=in_arr.replace(tzinfo=None),
        price_out=half, price_in=half,
        flights=(f"{x['airline']}{num}", ""),  # the cache has no return flight number
        stops=stops,
        source="cache",
    )


def fares(origins, windows, cfg, s: requests.Session, errors: list[str]) -> tuple[list[Fare], dict]:
    """All cached direct non-Ryanair round trips from our airports in the scanned months."""
    if not token():
        return [], {}
    try:
        ref = reference(s)
    except (requests.RequestException, ValueError, KeyError) as e:
        errors.append(f"Aviasales reference data: {e}")
        return [], {}
    out: list[Fare] = []
    for origin in origins:
        # A query without a destination returns only a sample of each route; it is used to find
        # the routes, then every route is asked month by month for all its date pairs.
        rows, routes = [], set()
        for m in months(windows):
            try:
                sample = fetch(origin, m, s)
            except (requests.RequestException, ValueError) as e:
                errors.append(f"Aviasales {origin} {m}: {e}")
                continue
            routes |= {x["destination"] for x in sample if x.get("airline") not in SKIP_AIRLINES}
        tc = cfg.get("transfers", {})
        if tc.get("max_stops"):
            # flights with a change: asked per window with exact dates (a month query returns one
            # mid-week sample per destination, which never fits a weekend)
            for w in windows:
                for out_d in (w.first_free - timedelta(days=1), w.first_free):
                    try:
                        rows += [x for x in fetch(origin, (out_d.isoformat(), w.last_free.isoformat()), s, direct=False)
                                 if x.get("transfers") or x.get("return_transfers")]
                    except (requests.RequestException, ValueError) as e:
                        errors.append(f"Aviasales {origin} {out_d} with changes: {e}")
        for dest in sorted(routes):
            for m in months(windows):
                try:
                    rows += fetch(origin, m, s, dest)
                except (requests.RequestException, ValueError) as e:
                    errors.append(f"Aviasales {origin}-{dest} {m}: {e}")
        seen = set()
        for x in rows:
            k = (x.get("airline"), x.get("flight_number"), x.get("destination"), x.get("departure_at"), x.get("return_at"))
            if k in seen:
                continue
            seen.add(k)
            try:
                f = to_fare(x, ref, cfg["search"]["adults"], tc.get("max_stops", 0), 60 * tc.get("max_travel_h", 0))
            except (KeyError, TypeError, ValueError) as e:
                errors.append(f"Aviasales {origin}: skipped fare ({type(e).__name__}: {e})")
                continue
            if f:
                out.append(f)
    return out, ref


def airport_info(code: str, ref: dict) -> dict | None:
    """Globe entry in the same shape as extras.airports()."""
    a = ref.get("airports", {}).get(code)
    if not a or not a.get("coordinates"):
        return None
    return {"name": a["name"], "country": ref["countries"].get(a.get("country_code"), ""),
            "lat": a["coordinates"]["lat"], "lon": a["coordinates"]["lon"], "from": []}
