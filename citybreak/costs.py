"""Door-to-door cost and feasibility of a trip from home."""
from __future__ import annotations

import math

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


@dataclass(frozen=True)
class Access:
    mode: str                 # "car", "public" (assumed times), "bus" or "train" (real timetables)
    cost_per_person: float    # for the scanned number of travellers
    fixed: float              # cost that does not depend on the group size (car)
    per_person: float         # cost per traveller (tickets)
    leave_home: datetime
    back_home: datetime
    detail: str


def parking_cost(days: int, per_day: float, per_week: float, tiers: list | None = None) -> float:
    """`tiers[i]` = price for i+1 days (official price list); otherwise per day capped by the week."""
    weeks, rest = divmod(days, 7)
    if tiers:
        rest_cost = tiers[rest - 1] if rest else 0
    else:
        rest_cost = min(rest * per_day, per_week)
    return weeks * per_week + min(rest_cost, per_week)


def access_options(airport_cfg: dict, cfg: dict, out_dep: datetime, in_arr: datetime,
                   adults: int, bus=None, rail=None) -> list[Access]:
    """`bus`: a flixbus.Timetable for this airport, `rail`: a rail.Rail with the train timetable."""
    buf = cfg["airport_buffer"]
    before = timedelta(minutes=buf["before_departure_min"])
    after = timedelta(minutes=buf["after_arrival_min"])
    opts: list[Access] = []

    car = airport_cfg.get("car")
    if car:
        leave = out_dep - before - timedelta(minutes=car["minutes"])
        back = in_arr + after + timedelta(minutes=car["minutes"])
        c = cfg["car"]
        fuel = 2 * car["km"] * c["fuel_l_per_100km"] / 100 * c["fuel_price_pln"]
        toll = car.get("toll_return", 0)
        free_from = car.get("toll_free_from")
        if free_from and out_dep.date() >= _as_date(free_from):
            toll = 0
        # Billed per started 24 h from entering to leaving the car park.
        stay = (in_arr + after) - (out_dep - before)
        days = max(1, math.ceil(stay / timedelta(hours=24)))
        park = parking_cost(days, car["parking_per_day"], car["parking_per_week"], car.get("parking_tiers"))
        total = fuel + toll + park
        opts.append(Access("car", round(total / adults, 2), round(total, 2), 0.0, leave, back,
                           f"paliwo {fuel:.0f} zł + parking {days} {'doba' if days == 1 else 'doby' if days < 5 else 'dób'} {park:.0f} zł"
                           + (f" + autostrada {toll:.0f} zł" if toll else "")))

    tc = airport_cfg.get("train")
    pub = airport_cfg.get("public")
    if tc and rail is not None and tc.get("replaces_public"):
        pub = None  # the real train timetable replaces the assumed train times
    if tc and rail is not None:
        opts += _train(tc, rail, out_dep - before, in_arr + after)
    if pub:
        leave = out_dep - before - timedelta(minutes=pub["minutes"])
        back = in_arr + after + timedelta(minutes=pub["minutes"])
        first, last = _t(pub.get("service_from", "04:30")), _t(pub.get("service_to", "23:30"))
        # Public transport must run when we set off and when we come back.
        if _in_service(leave, first, last) and _in_service(in_arr + after, first, last):
            opts.append(Access("public", round(2 * pub["cost_one_way"], 2), 0.0,
                               round(2 * pub["cost_one_way"], 2), leave, back,
                               "komunikacja publiczna w obie strony"))

    bc = airport_cfg.get("bus")
    if bc and bus is not None:
        walk = timedelta(minutes=bc["to_stop_minutes"])
        latest_arr = out_dep - before
        wait = timedelta(hours=bc.get("max_wait_h", 3))
        there = [r for d in (out_dep.date() - timedelta(days=1), out_dep.date())
                 for r in bus.rides("there", d) if latest_arr - wait <= r[1] <= latest_arr]
        ready = in_arr + after
        back = [r for d in (ready.date(), ready.date() + timedelta(days=1))
                for r in bus.rides("back", d) if r[0] >= ready]
        if there and back:
            go, ret = max(there), min(back)
            if ret[0] - ready <= wait:
                pp = round(go[2] + ret[2], 2)
                opts.append(Access("bus", pp, 0.0, pp, go[0] - walk, ret[1] + walk,
                                   f"{bc['name']} {go[0]:%H:%M} z Katowic, powrót {ret[0]:%H:%M} z lotniska"))
    return opts


AGENCY = {"IC": "Intercity", "PR": "Polregio", "KS": "Koleje Śląskie", "KML": "Koleje Małopolskie"}


def _train(tc: dict, rail, latest_arr: datetime, ready: datetime) -> list[Access]:
    """Latest train journey reaching the airport station by `latest_arr` (not hours early) and
    the earliest one back after `ready`; fares per carrier from config (GTFS has none)."""
    walk = timedelta(minutes=tc["to_station_minutes"])
    wait = timedelta(hours=tc.get("max_wait_h", 3))
    longest = timedelta(hours=tc.get("max_ride_h", 2.5))   # no night waits at a change station
    there = [j for d in (latest_arr.date() - timedelta(days=1), latest_arr.date())
             for j in rail.journeys(tc["from"], tc["to"], tc.get("via"), d)
             if latest_arr - wait <= j[-1][1] <= latest_arr and j[-1][1] - j[0][0] <= longest]
    back = [j for d in (ready.date(), ready.date() + timedelta(days=1))
            for j in rail.journeys(tc["to"], tc["from"], tc.get("via"), d)
            if ready <= j[0][0] <= ready + wait and j[-1][1] - j[0][0] <= longest]
    if not there or not back:
        return []
    go = max(there, key=lambda j: (j[0][0], -len(j)))      # leave home as late as possible
    ret = min(back, key=lambda j: (j[-1][1], len(j)))      # home as early as possible

    def fare(j, main):
        # main line ticket by carrier; with a change point (KRK) plus the airport line ticket
        return tc["fares"].get(main[2], tc["fares"]["default"]) + (tc["fare_airport_leg"] if tc.get("via") else 0)
    pp = round(fare(go, go[0]) + fare(ret, ret[-1]), 2)

    def desc(j, start):
        names = ", ".join(dict.fromkeys(AGENCY.get(leg[2], leg[2]) for leg in j))
        return f"{j[0][0]:%H:%M} z {start} ({names}{', przesiadka ' + tc['via'] if len(j) > 1 else ''})"
    return [Access("train", pp, 0.0, pp, go[0][0] - walk, ret[-1][1] + walk,
                   f"pociąg {desc(go, 'Katowic')}, powrót {desc(ret, 'lotniska')}; ceny biletów orientacyjne")]


def _in_service(dt: datetime, first: time, last: time) -> bool:
    return first <= dt.time() <= last


def _t(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def _as_date(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def nights(out_arr: datetime, in_dep: datetime) -> int:
    # An arrival after midnight still needs the bed from the previous evening.
    check_in = (out_arr - timedelta(hours=5)).date()
    return max(0, (in_dep.date() - check_in).days)


def hours_on_site(out_arr: datetime, in_dep: datetime) -> float:
    return round((in_dep - out_arr).total_seconds() / 3600, 1)

