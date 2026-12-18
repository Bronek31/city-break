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


def searches_left(s: requests.Session) -> int:
    r = s.get(ACCOUNT, params={"api_key": key()}, timeout=20)
    r.raise_for_status()
    a = r.json()
    if a.get("plan_monthly_price") not in (0, 0.0, None):
        # a paid plan would bill for usage: stay out unless the owner changes this on purpose
        raise ValueError(f"SerpApi plan {a.get('plan_name')} is not free, live checks skipped")
    return int(a.get("total_searches_left") or 0)


def check(t: dict, adults: int, s: requests.Session) -> float | None:
    """Total price for `adults` of this exact outbound flight with a return on the same day,
    or None when Google Flights does not list it (sold out, not flying, stale cache)."""
    r = s.get(SEARCH, timeout=60, params=dict(
        engine="google_flights", departure_id=t["origin"], arrival_id=t["dest"],
        outbound_date=t["out_dep"][:10], return_date=t["in_dep"][:10], type=1, stops=1,
        adults=adults, currency="PLN", hl="pl", gl="pl", api_key=key()))
    r.raise_for_status()
    d = r.json()
    if d.get("error"):
        raise ValueError(d["error"])
    want = norm(t["flights"][0])
    for f in (d.get("best_flights") or []) + (d.get("other_flights") or []):
        legs = f.get("flights") or []
        if len(legs) == 1 and norm(legs[0].get("flight_number", "")) == want \
                and legs[0]["departure_airport"].get("time", "")[:16] == t["out_dep"][:16].replace("T", " "):
            return float(f["price"]) if f.get("price") else None
    return None


def apply_price(t: dict, pp: float, checked: str) -> None:
    t["price_flights"] = round(pp, 2)
    t["total"] = round(pp + t["access_cost"] + (t["transfer"]["pp"] if t["transfer"] else 0), 2)
    t["price_source"] = "live"
    t["price_checked"] = checked


def confirm(trips: list[dict], previous: list[dict], cfg: dict, s: requests.Session,
            errors: list[str]) -> list[dict]:
    """Confirm cache-priced trips: reuse checks from the last days, then spend today's budget on
    the trips closest to being pearls. Trips Google Flights does not list are dropped."""
    lc = cfg["live"]
    today = date.today()
    recent = {t["id"]: t for t in previous if t.get("price_source") == "live"
              and t.get("price_checked", "") >= (today - timedelta(days=lc["reuse_days"])).isoformat()}
    for t in trips:
        old = recent.get(t["id"])
        if t.get("price_source") == "cache" and old:
            apply_price(t, old["price_flights"], old["price_checked"])
    if not key():
        return trips
    try:
        budget = min(lc["daily_checks"], searches_left(s) - lc["keep_left"])
    except (requests.RequestException, ValueError) as e:
        errors.append(f"SerpApi account: {e}")
        return trips
    # closest to a pearl first: everything but price fine, then cheapest
    todo = sorted((t for t in trips if t.get("price_source") == "cache"),
                  key=lambda t: (t["hours_on_site"] < cfg["pearl"]["min_hours_on_site"], t["total"]))
    gone = set()
    adults = cfg["search"]["adults"]
    for t in todo[:max(budget, 0)]:
        try:
            total = check(t, adults, s)
        except (requests.RequestException, ValueError, KeyError) as e:
            errors.append(f"SerpApi {t['id']}: {e}")
            break
        if total is None:
            gone.add(t["id"])
        else:
            apply_price(t, total / adults, today.isoformat())
    print(f"live check: {min(len(todo), max(budget, 0))} searched, {len(gone)} not on sale, "
          f"{sum(t.get('price_source') == 'live' for t in trips)} trips with a live price")
    return [t for t in trips if t["id"] not in gone]
