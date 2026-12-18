"""Real train timetable to the airports from the open GTFS of all Polish trains
(mkuran.pl/gtfs/polish_trains.zip: PKP Intercity, Polregio, Koleje Śląskie, Koleje Małopolskie...).

No fares in GTFS: ticket prices come from config.toml per carrier. The feed covers about 30 days;
later days use the same weekday from the feed's last week (timetables repeat weekly).
"""
from __future__ import annotations

import csv
import io
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import holidays
import requests

URL = "https://mkuran.pl/gtfs/polish_trains.zip"
Leg = tuple  # (departure datetime, arrival datetime, agency id)


def download(dest: Path, s: requests.Session) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_mtime > (datetime.now() - timedelta(hours=12)).timestamp():
        return dest
    with s.get(URL, timeout=120, stream=True) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return dest


def _secs(hms: str) -> int:
    h, m, sec = (int(x) for x in hms.split(":"))
    return h * 3600 + m * 60 + sec


class Rail:
    SPECIAL = set()  # extra reduced-timetable days could go here (e.g. 24.12 is already a holiday in PL)
    def __init__(self, zip_path: Path, stations: set[str]):
        z = zipfile.ZipFile(zip_path)
        rd = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig"))
        name = {s["stop_id"]: s["stop_name"] for s in rd("stops.txt")}
        agency = {r["route_id"]: r["agency_id"] for r in rd("routes.txt")}
        trips = {t["trip_id"]: (t["service_id"], agency.get(t["route_id"], "?")) for t in rd("trips.txt")}
        self.days: dict[str, set[date]] = defaultdict(set)
        for c in rd("calendar_dates.txt"):
            if c["exception_type"] == "1":
                self.days[c["service_id"]].add(datetime.strptime(c["date"], "%Y%m%d").date())
        self.stations = set(name.values())
        feed = next(rd("feed_info.txt"))
        self.end = datetime.strptime(feed["feed_end_date"], "%Y%m%d").date()
        stops: dict[str, list] = defaultdict(list)
        for r in rd("stop_times.txt"):
            n = name.get(r["stop_id"])
            if n in stations:
                stops[r["trip_id"]].append((int(r["stop_sequence"]), n, _secs(r["arrival_time"]), _secs(r["departure_time"])))
        # trip -> (service, agency, [(station, arr_s, dep_s)] in order)
        self.trips = [(trips[t][0], trips[t][1], [(n, a, d) for _, n, a, d in sorted(v)])
                      for t, v in stops.items() if t in trips and len(v) > 1]

    def _feed_day(self, day: date) -> date:
        """`day` itself while the feed covers it, else the same weekday from the feed's last weeks
        that is not a public holiday (a holiday beyond the feed takes a Sunday timetable)."""
        if day <= self.end:
            return day
        pl = holidays.PL(years=range(day.year - 1, day.year + 1))
        weekday = 6 if day in pl else day.weekday()
        d = self.end - timedelta(days=(self.end.weekday() - weekday) % 7)
        for _ in range(4):
            if d not in pl and d not in self.SPECIAL:
                return d
            d -= timedelta(days=7)
        return d

    def legs(self, a: str, b: str, day: date) -> list[Leg]:
        """Direct trains from station a to station b whose service runs on `day` (by service date)."""
        fd = self._feed_day(day)
        base = datetime.combine(day, datetime.min.time())
        out = []
        for service, ag, seq in self.trips:
            if fd not in self.days.get(service, ()):
                continue
            names = [n for n, _, _ in seq]
            if a in names and b in names and names.index(a) < names.index(b):
                dep = seq[names.index(a)][2]
                arr = seq[names.index(b)][1]
                out.append((base + timedelta(seconds=dep), base + timedelta(seconds=arr), ag))
        return sorted(out)

    def journeys(self, a: str, b: str, via: str | None, day: date, change_min: int = 8) -> list[list[Leg]]:
        """Direct trains a->b plus a->via->b with at least `change_min` minutes to change."""
        out = [[leg] for leg in self.legs(a, b, day)]
        if via:
            second = self.legs(via, b, day) + self.legs(via, b, day + timedelta(days=1))
            for first in self.legs(a, via, day):
                nxt = [s for s in second if s[0] >= first[1] + timedelta(minutes=change_min)]
                if nxt:
                    out.append([first, min(nxt)])
        return out
