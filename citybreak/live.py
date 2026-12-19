"""Live price check of the best cached (non-Ryanair) trips on Google Flights through SerpApi.

The free SerpApi plan has 250 searches a month and no card, so it cannot charge. The scan runs
once a day and spends at most `live.daily_checks` searches, and never the last `live.keep_left`
of the month. The account endpoint is free and is asked first. Needs SERPAPI_KEY in the
environment (a GitHub Actions secret); without it this is skipped and trips keep cache prices.
"""
from __future__ import annotations

import os
from datetime import date, timedelta

import requests

ACCOUNT = "https://serpapi.com/account.json"
SEARCH = "https://serpapi.com/search.json"


def key() -> str | None:
    return os.environ.get("SERPAPI_KEY") or None


def norm(flight_number: str) -> str:
    return flight_number.replace(" ", "").upper()


NO_RESULTS = "hasn't returned any results"


def searches_left(s: requests.Session) -> int:
    r = s.get(ACCOUNT, params={"api_key": key()}, timeout=20)
    r.raise_for_status()
    a = r.json()
    # Only an explicitly free plan may be used: a paid plan bills for searches.
    if a.get("plan_id") != "free" and a.get("plan_monthly_price") not in (0, 0.0):
        raise ValueError(f"SerpApi plan {a.get('plan_name')!r} is not the free plan, live checks skipped")
    return int(a.get("total_searches_left") or 0)


def _search(params: dict, s: requests.Session) -> list[dict] | None:
    """Flight options of one Google Flights search, None when Google lists nothing."""
    r = s.get(SEARCH, timeout=60, params={**params, "api_key": key()})
    r.raise_for_status()
    d = r.json()
    if d.get("error"):
        if NO_RESULTS in d["error"]:
            return None
        raise ValueError(d["error"])
    return (d.get("best_flights") or []) + (d.get("other_flights") or [])


def _pick(options: list[dict] | None, flight_number: str | None, dep: str) -> dict | None:
    """The single-leg option leaving at `dep` (local 'YYYY-MM-DDTHH:MM'), by flight number if known."""
    for f in options or []:
        legs = f.get("flights") or []
        if len(legs) != 1:
            continue
        leg = legs[0]
        if leg["departure_airport"].get("time", "")[:16] != dep[:16].replace("T", " "):
            continue
        if flight_number and norm(leg.get("flight_number", "")) != norm(flight_number):
            continue
        return f
    return None


def check(t: dict, adults: int, s: requests.Session) -> tuple[float, str] | None:
    """(total price for `adults`, return flight number) of exactly this outbound AND return flight,
    or None when Google Flights does not list them. Costs two searches: the first lists outbounds
    (priced with the cheapest return), the second, by departure_token, the returns of our outbound."""
    base = dict(engine="google_flights", departure_id=t["origin"], arrival_id=t["dest"],
                outbound_date=t["out_dep"][:10], return_date=t["in_dep"][:10], type=1, stops=1,
                adults=adults, currency="PLN", hl="pl", gl="pl")
    out = _pick(_search(base, s), t["flights"][0], t["out_dep"])
    if not out or not out.get("departure_token"):
        return None
    back = _pick(_search({**base, "departure_token": out["departure_token"]}, s), None, t["in_dep"])
    if not back or not back.get("price"):
        return None
    return float(back["price"]), norm(back["flights"][0].get("flight_number", ""))


def apply_price(t: dict, pp: float, checked: str, back_flight: str = "") -> None:
    t["price_flights"] = round(pp, 2)
    t["total"] = round(pp + t["access_cost"] + (t["transfer"]["pp"] if t["transfer"] else 0), 2)
    t["price_source"] = "live"
    t["price_checked"] = checked
    if back_flight and not t["flights"][1]:
        t["flights"] = [t["flights"][0], back_flight]


def confirm(trips: list[dict], prev: dict, cfg: dict, s: requests.Session,
            errors: list[str]) -> tuple[list[dict], list[dict]]:
    """Confirm cache-priced trips: reuse checks from the last days, then spend today's budget on
    the trips closest to being pearls. Trips Google Flights does not list are dropped and
    remembered (`not_listed`) so they do not eat the budget again for `reuse_days`.
    Searches already spent today (an earlier full scan, e.g. a manual run) are taken off the
    daily budget, so SerpApi stays at `daily_checks` a day however often the scan runs.
    Returns (trips, not_listed, {"date", "searches"} spent today)."""
    lc = cfg["live"]
    today = date.today()
    since = (today - timedelta(days=lc["reuse_days"])).isoformat()
    recent = {t["id"]: t for t in prev.get("trips", []) if t.get("price_source") == "live"
              and t.get("price_checked", "") >= since}
    not_listed = [x for x in prev.get("not_listed", []) if x.get("checked", "") >= since]
    gone = {x["id"] for x in not_listed}
    used = prev.get("live_spent", {})
    already = used.get("searches", 0) if used.get("date") == today.isoformat() else 0
    spent = 0
    for t in trips:
        old = recent.get(t["id"])
        if t.get("price_source") == "cache" and old:
            apply_price(t, old["price_flights"], old["price_checked"], old["flights"][1])
    if key():
        try:
            budget = min(lc["daily_checks"] - already, searches_left(s) - lc["keep_left"])
        except (requests.RequestException, ValueError) as e:
            errors.append(f"SerpApi account: {e}")
            budget = 0
        # closest to a pearl first: enough time on site, then cheapest
        todo = sorted((t for t in trips if t.get("price_source") == "cache" and t["id"] not in gone
                       and not t.get("stops")),  # the check matches nonstop flights only
                      key=lambda t: (t["hours_on_site"] < cfg["pearl"]["min_hours_on_site"], t["total"]))
        adults, checked = cfg["search"]["adults"], 0
        for t in todo:
            if spent + 2 > budget:
                break
            try:
                res = check(t, adults, s)
            except (requests.RequestException, ValueError, KeyError) as e:
                errors.append(f"SerpApi {t['id']}: {e}")
                break
            spent += 2
            checked += 1
            if res is None:
                gone.add(t["id"])
                not_listed.append({"id": t["id"], "checked": today.isoformat()})
            else:
                apply_price(t, res[0] / adults, today.isoformat(), res[1])
        print(f"live check: {checked} trips checked (<= {spent} searches), {len(gone)} not listed, "
              f"{sum(t.get('price_source') == 'live' for t in trips)} trips with a live price")
    return ([t for t in trips if t["id"] not in gone], not_listed,
            {"date": today.isoformat(), "searches": already + spent})
