"""Door-to-door cost and feasibility of a trip from home."""
from __future__ import annotations

import math

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


@dataclass(frozen=True)
class Access:
    mode: str                 # "car", "public" or "bus" (timetabled coach to the airport)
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
                   adults: int, bus=None) -> list[Access]:
    """`bus`: a flixbus.Timetable for this airport, or None."""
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

    pub = airport_cfg.get("public")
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

