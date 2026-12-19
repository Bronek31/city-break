"""Find weekend city breaks from home and write site/trips.json.

Usage: uv run python -m citybreak.run [--weeks N] [--quick]

--quick rescans only Ryanair (live, free) and keeps everything else from the previous
trips.json: other airlines, live checks, packages and deal posts. Used for the extra
checks during the day, so a one-day Ryanair sale is not missed; it never calls SerpApi.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import tomllib
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from . import aviasales, extras, flixbus, history, live, packages, rail, ryanair
from .costs import access_options, hours_on_site, nights
from .windows import Window, free_windows

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "trips.json"
HISTORY = ROOT / "site" / "history.json"
MIN_RYANAIR = 50  # fewer Ryanair trips than this = blocked or broken scan: keep the old data
NOTIFIED_DAYS = 14  # a trip alerted once is not pushed again for this long, even if it flaps
GUIDES = ROOT / "site" / "guides"


def load_transfers(pln: dict) -> dict:
    """IATA -> airport-to-centre transfer from the city guides, in PLN per person one way."""
    out = {}
    for f in sorted(GUIDES.glob("*.json")):
        try:
            g = json.loads(f.read_text(encoding="utf-8"))
            tr = g["transfer"]
            rate = pln.get(g["currency"])
            if rate is None or tr.get("price") is None:
                continue
            out[g["iata"]] = {"pln": round(tr["price"] * rate, 2), "minutes": tr.get("minutes") or 0,
                              "target_city": g.get("target_city"), "how": tr.get("how")}
        except (ValueError, KeyError, TypeError) as e:
            print(f"guide {f.name} skipped: {e}")
    return out


def load_config() -> dict:
    with open(ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)


def fetch_window(origin: str, ap_cfg: dict, cfg: dict, w: Window,
                 s: requests.Session, errors: list[str]) -> list[ryanair.Fare]:
    """Query Ryanair for one airport and one free-time window."""
    fastest = min(m["minutes"] for k, m in ap_cfg.items() if isinstance(m, dict) and "minutes" in m)
    earliest_dep = w.leave_home + timedelta(minutes=fastest + cfg["airport_buffer"]["before_departure_min"])
    kw = dict(currency=cfg["search"]["currency"], adults=cfg["search"]["adults"],
              session=s, errors=errors)
    min_hours = cfg["pearl"]["min_hours_on_site"]
    fares: list[ryanair.Fare] = []
    # The API returns only the cheapest round trip per destination, so ask for every
    # (outbound day, return day) pair separately - otherwise a cheap one-night trip hides
    # a better Fri->Sun one. Pairs that cannot give min_hours on site are skipped.
    for out_day in pair_days(earliest_dep, w):
        t_from = earliest_dep.time() if out_day == earliest_dep.date() else datetime.min.time()
        for in_day in pair_days(earliest_dep, w, after=out_day):
            span = datetime.combine(in_day, datetime.max.time()) - datetime.combine(out_day, t_from)
            if span < timedelta(hours=min_hours):
                continue
            try:
                fares += ryanair.round_trips(origin, out_day, out_day, in_day, in_day,
                                             out_time_from=t_from.strftime("%H:%M"), **kw)
            except (requests.RequestException, ValueError) as e:  # one bad call, keep the rest
                errors.append(f"{origin} {out_day}->{in_day}: {e}")
    return fares


def pair_days(earliest_dep: datetime, w: Window, after: date | None = None) -> list[date]:
    """Outbound days (earliest departure day .. day before the last free day) or,
    with `after`, return days (after+1 .. last free day)."""
    if after is None:
        d, last = earliest_dep.date(), w.last_free - timedelta(days=1)
    else:
        d, last = after + timedelta(days=1), w.last_free
    days = []
    while d <= last:
        days.append(d)
        d += timedelta(days=1)
    return days


def build_trip(f: ryanair.Fare, ap_cfg: dict, cfg: dict, w: Window,
               transfers: dict | None = None, bus=None, trains=None) -> dict | None:
    adults = cfg["search"]["adults"]
    feasible = [a for a in access_options(ap_cfg, cfg, f.out_dep, f.in_arr, adults, bus, trains)
                if a.leave_home >= w.leave_home and a.back_home <= w.back_home]
    if not feasible:
        return None
    acc = min(feasible, key=lambda a: a.cost_per_person)
    n = nights(f.out_arr, f.in_dep)
    pp = round(f.price / adults, 2)  # Ryanair returns the total for all passengers
    tr = (transfers or {}).get(f.dest)
    tr_pp = round(2 * tr["pln"], 2) if tr else 0.0           # there and back
    tr_h = 2 * tr["minutes"] / 60 if tr else 0.0
    # Time in the city: landing -> leaving for the return flight, minus the airport
    # buffers at the destination and the transfer both ways.
    buf = cfg["airport_buffer"]
    buf_h = (buf["after_arrival_min"] + buf["before_departure_min"]) / 60
    leave_centre = f.in_dep - timedelta(minutes=buf["before_departure_min"] + (tr["minutes"] if tr else 0))
    return {
        "id": f"{f.origin}-{f.dest}-{f.out_dep:%Y%m%d%H%M}-{f.in_dep:%Y%m%d%H%M}" + (f"-s{f.stops}" if f.stops else ""),
        "carrier": f.carrier, "origin": f.origin, "origin_name": ap_cfg["name"],
        "dest": f.dest, "city": f.city, "country": f.country,
        "out_dep": f.out_dep.isoformat(), "out_arr": f.out_arr.isoformat(),
        "in_dep": f.in_dep.isoformat(), "in_arr": f.in_arr.isoformat(),
        "flights": list(f.flights),
        "price_flights": pp,                       # per person
        "scanned_for": adults,
        "access": [{"mode": a.mode, "fixed": a.fixed, "per_person": a.per_person,
                    "detail": a.detail, "leave_home": a.leave_home.isoformat(),
                    "back_home": a.back_home.isoformat()} for a in feasible],
        "access_mode": acc.mode, "access_cost": acc.cost_per_person, "access_detail": acc.detail,
        "leave_home": acc.leave_home.isoformat(), "back_home": acc.back_home.isoformat(),
        "transfer": ({"pp": tr_pp, "minutes": tr["minutes"], "how": tr["how"],
                      "target_city": tr["target_city"]} if tr else None),
        "total": round(pp + acc.cost_per_person + tr_pp, 2),  # per person, for `adults` travellers
        "nights": n, "hours_on_site": round(hours_on_site(f.out_arr, f.in_dep) - tr_h - buf_h, 1),
        "leave_centre": leave_centre.isoformat(),
        "window": {"from": w.first_free.isoformat(), "to": w.last_free.isoformat(),
                   "long": w.is_long, "holidays": list(w.holiday_names)},
        "check_in": (f.out_arr - timedelta(hours=5)).date().isoformat() if n else None,
        "check_out": f.in_dep.date().isoformat() if n else None,
        "price_source": f.source,
        "stops": f.stops,
    }


def mark_pearls(trips: list[dict], cfg: dict) -> None:
    p = cfg["pearl"]
    # "Usual price" compares flight prices only: getting to KRK costs more than to KTW,
    # and mixing that in would make KTW look cheap and KRK never a pearl.
    by_dest: dict[str, list[float]] = {}
    for t in trips:
        if not t.get("stops"):  # cheap one-change fares would pull the usual direct price down
            by_dest.setdefault(t["dest"], []).append(t["price_flights"])
    for t in trips:
        if t["dest"] not in by_dest:
            by_dest[t["dest"]] = [t["price_flights"]]
        med = statistics.median(by_dest[t["dest"]])
        t["median_flights"] = round(med, 2)
        t["median_n"] = len(by_dest[t["dest"]])
        ratio = t["price_flights"] / med if med else 1.0
        t["vs_median"] = round(ratio, 2)
        reasons = []
        if t["total"] > p["max_total_pln"]:
            reasons.append("za drogo")       # the UI re-checks this one for the chosen number of people
        if t["hours_on_site"] < p["min_hours_on_site"]:
            reasons.append("za krótko na miejscu")
        if t.get("stops"):
            reasons.append("przesiadka")      # shown when cheap, but never a pearl
        if t.get("price_source") == "cache":
            reasons.append("cena niepotwierdzona")  # cached search price, not checked live
        if len(by_dest[t["dest"]]) < 3:
            reasons.append("brak porównania")  # a pearl must prove it is cheaper than usual
        elif ratio > p["max_vs_median"]:
            reasons.append("zwykła cena")
        t["pearl"] = not reasons
        t["not_pearl_because"] = reasons


def alert(t: dict, cfg: dict) -> bool:
    """Worth a phone notification: a pearl at a big drop, or flights so cheap (sale fares)
    that the usual price does not matter, as long as there is time on site and the price is checked."""
    n = cfg["notify"]
    if t.get("pearl") and t.get("vs_median", 1) <= n["max_vs_median"]:
        return True
    blocking = {"za krótko na miejscu", "cena niepotwierdzona", "za drogo", "przesiadka"}
    return t.get("price_flights", 1e9) <= n["max_flights_pp"] and not blocking & set(t.get("not_pearl_because", []))


def dedupe(trips: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for t in trips:
        rank = lambda x: (x.get("price_source") == "cache", x["total"])  # a checked price wins a tie
        if t["id"] not in seen or rank(t) < rank(seen[t["id"]]):
            seen[t["id"]] = t
    return list(seen.values())


def carried_over(prev: dict, windows: list[Window], now: datetime) -> list[dict]:
    """Trips of the previous scan that a quick (Ryanair-only) scan does not refresh:
    other airlines, live-checked and one-change fares, still in a current window and not gone."""
    froms = {w.first_free.isoformat() for w in windows}
    return [t for t in prev.get("trips", [])
            if t.get("price_source", "ryanair") != "ryanair"
            and t["window"]["from"] in froms and t["leave_home"] >= now.isoformat(timespec="minutes")]


def merge_airports(old: dict, new: dict) -> dict:
    out = {k: {**v, "from": list(v.get("from", []))} for k, v in old.items()}
    for k, v in new.items():
        froms = list(dict.fromkeys(out.get(k, {}).get("from", []) + v.get("from", [])))
        out[k] = {**out.get(k, {}), **v, "from": froms}
    return out


def notifications(trips: list[dict], prev: dict, cfg: dict, today: date) -> tuple[list[str], dict]:
    """New alert ids to push, and the updated {id: first alerted day} memory. A trip that drops
    out of one scan and comes back (Ryanair answers flap) is not pushed twice."""
    cutoff = (today - timedelta(days=NOTIFIED_DAYS)).isoformat()
    seen = {k: v for k, v in prev.get("notified", {}).items() if v >= cutoff}
    before = set(seen) | {p["id"] for p in prev.get("trips", []) if alert(p, cfg)}
    now_alert = [t["id"] for t in trips if alert(t, cfg)]
    new = [i for i in now_alert if i not in before]
    for i in now_alert:  # "last seen as an alert": forgotten only 14 days after it stops alerting
        seen[i] = today.isoformat()
    return new, seen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--quick", action="store_true", help="Ryanair only, keep the rest of the last scan")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_config()
    weeks = args.weeks or cfg["search"]["weeks_ahead"]
    windows = free_windows(date.today(), weeks, cfg["work"]["start"], cfg["work"]["end"],
                           now=datetime.now(), back_home_by=cfg["work"].get("back_home_by"))
    now = datetime.now()
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    quick = args.quick and bool(prev.get("trips"))
    if args.quick and not quick:
        print("no previous scan to keep, running a full scan")
    s = requests.Session()
    trips, errors = [], []
    try:
        fx = extras.rates(s)
    except (requests.RequestException, ValueError, KeyError) as e:
        fx = prev.get("rates") or {"date": None, "pln": {"PLN": 1.0}}
        errors.append(f"NBP rates: {e}")
    try:
        airports = extras.airports(cfg["airports"], s)
    except (requests.RequestException, ValueError, KeyError) as e:
        airports = {}
        errors.append(f"routes: {e}")
    transfers = load_transfers(fx["pln"])
    try:
        stations = {v for a in cfg["airports"].values() for k, v in a.get("train", {}).items()
                    if k in ("from", "to", "via")}
        trains = rail.Rail(rail.download(ROOT / ".cache" / "polish_trains.zip", s), stations)
        if missing := stations - trains.stations:
            raise ValueError(f"stations not in the timetable: {sorted(missing)}")
        print(f"train timetable until {trains.end}, {len(trains.trips)} trains at our stations")
    except (requests.RequestException, OSError, KeyError, ValueError) as e:
        trains = None
        errors.append(f"train timetable: {e}")
    buses = {o: flixbus.Timetable(a["bus"]["home_city"], a["bus"]["airport_city"], s, errors)
             for o, a in cfg["airports"].items() if "bus" in a}
    print(f"{len(airports)} destinations, {len(transfers)} guides with transfer data")
    for w in windows:
        for origin, ap_cfg in cfg["airports"].items():
            try:
                fares = fetch_window(origin, ap_cfg, cfg, w, s, errors)
            except (requests.RequestException, ValueError) as e:
                errors.append(f"{origin} {w.first_free}: {e}")
                continue
            for f in fares:
                t = build_trip(f, ap_cfg, cfg, w, transfers, buses.get(origin), trains)
                if t:
                    trips.append(t)
        print(f"{w.first_free}..{w.last_free}: {len(trips)} trips so far")
    n_ryanair = len(trips)
    if n_ryanair < MIN_RYANAIR:
        print(f"only {n_ryanair} Ryanair trips (blocked?), keeping the previous data; errors: {errors[:5]}")
        sys.exit(2)
    if quick:
        trips += carried_over(prev, windows, now)
        airports = merge_airports(prev.get("airports", {}), airports)
        print(f"quick scan: {n_ryanair} Ryanair trips, {len(trips) - n_ryanair} kept from the last full scan")
        other, ref = [], {}
    else:
        other, ref = aviasales.fares(cfg["airports"], windows, cfg, s, errors)
    for f in other:
        if f.origin not in cfg["airports"]:
            continue
        for w in windows:
            t = build_trip(f, cfg["airports"][f.origin], cfg, w, transfers, buses.get(f.origin), trains)
            if t and f.stops and (t["total"] > cfg["pearl"]["max_total_pln"]
                                  or t["hours_on_site"] < cfg["pearl"]["min_hours_on_site"]):
                t = None  # a change only makes sense when it is cheap and leaves the full weekend
            if t:
                trips.append(t)
                if f.dest not in airports and (info := aviasales.airport_info(f.dest, ref)):
                    airports[f.dest] = info
                if f.origin not in airports.get(f.dest, {}).get("from", [f.origin]):
                    airports[f.dest]["from"].append(f.origin)
                break
    if not quick:
        print(f"{len(other)} cached fares of other airlines, {len(trips) - n_ryanair} fit a free window")
    trips = dedupe(trips)
    old_pkgs = [p for p in prev.get("packages", []) if p["out_date"] > date.today().isoformat()]
    if quick:
        not_listed, live_spent = prev.get("not_listed", []), prev.get("live_spent", {})
        pkgs, deals = old_pkgs, prev.get("deals", [])
    else:
        trips, not_listed, live_spent = live.confirm(trips, prev, cfg, s, errors)
        pkgs = packages.itaka(windows, cfg, s, errors)
        if not pkgs and any(e.startswith("Itaka") for e in errors):
            pkgs = old_pkgs  # blocked or changed page: keep the packages that have not left yet
            print(f"Itaka failed, kept {len(pkgs)} packages from the previous scan")
        deals = packages.deal_feeds(s, errors)
        print(f"{len(pkgs)} Itaka packages fit a free window, {len(deals)} deal posts from KTW/KRK")
    mark_pearls(trips, cfg)
    new_pearls, notified = notifications(trips, prev, cfg, date.today())
    trips.sort(key=lambda t: t["total"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "generated_at": now.isoformat(timespec="minutes"),
        # the gate in scan.yml runs one full scan a day (SerpApi quota); quick scans keep its time
        "full_scan_at": (prev.get("full_scan_at") or prev.get("generated_at")) if quick
                        else now.isoformat(timespec="minutes"),
        "quick": quick,
        "windows": [{"from": w.first_free.isoformat(), "to": w.last_free.isoformat(),
                     "long": w.is_long, "holidays": list(w.holiday_names)} for w in windows],
        "errors": errors,
        "scanned_for": cfg["search"]["adults"],
        "pearl_rules": cfg["pearl"],
        "rates": fx,
        "origins": extras.origin_coords(),
        "airports": airports,
        "trips": trips,
        "new_pearls": new_pearls,   # alerts not pushed before -> phone notifications
        "notified": notified,
        "not_listed": not_listed,
        "live_spent": live_spent,   # SerpApi searches spent today, so a second full scan cannot double it   # cache fares Google Flights did not list, not rechecked for a few days
        "packages": pkgs,
        "deals": deals,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    history.save(HISTORY, history.update(history.load(HISTORY), trips, date.today()))
    pearls = [t for t in trips if t["pearl"]]
    print(f"\n{len(trips)} trips, {len(pearls)} pearls, {len(errors)} errors -> {OUT}")
    for t in pearls[:10]:
        print(f"  {t['total']:>7.0f} zł  {t['city']:<14} {t['out_dep'][:16]} -> {t['in_dep'][:16]}"
              f"  z {t['origin']} ({t['access_mode']})  {t['hours_on_site']}h")


if __name__ == "__main__":
    main()
