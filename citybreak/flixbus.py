"""Direct coach timetable Katowice <-> Kraków Airport from FlixBus's public search API
(the one flixbus.pl uses; unofficial, no key). Fetched lazily per day and cached for the scan.
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime

import requests

URL = "https://global.api.flixbus.com/search/service/v4/search"
HEADERS = {"User-Agent": "Mozilla/5.0 (city-break personal fare watcher)"}


class Timetable:
    """Departures between `home_city` and `airport_city` (FlixBus city ids), per day and direction."""

    def __init__(self, home_city: str, airport_city: str, s: requests.Session, errors: list[str]):
        self.ids = {"there": (home_city, airport_city), "back": (airport_city, home_city)}
        self.s, self.errors = s, errors
        self.cache: dict[tuple[str, date], list[tuple[datetime, datetime, float]]] = {}

    def rides(self, direction: str, day: date) -> list[tuple[datetime, datetime, float]]:
        """[(departure, arrival, price per adult)] for rides leaving on `day` (local time), sorted."""
        k = (direction, day)
        if day < date.today():
            return []  # an early flight looks at the evening before, which may already be gone
        if k not in self.cache:
            self.cache[k] = self._fetch(*self.ids[direction], day)
        return self.cache[k]

    def _fetch(self, frm: str, to: str, day: date) -> list[tuple[datetime, datetime, float]]:
        try:
            r = self.s.get(URL, headers=HEADERS, timeout=30, params=dict(
                from_city_id=frm, to_city_id=to, departure_date=day.strftime("%d.%m.%Y"),
                products=json.dumps({"adult": 1}), currency="PLN", locale="pl", search_by="cities"))
            time.sleep(1)
            r.raise_for_status()
            out = []
            for trip in r.json().get("trips", []):
                for v in trip.get("results", {}).values():
                    if v.get("status") != "available":
                        continue
                    dep = datetime.fromisoformat(v["departure"]["date"]).replace(tzinfo=None)
                    arr = datetime.fromisoformat(v["arrival"]["date"]).replace(tzinfo=None)
                    if dep.date() == day and (arr - dep).total_seconds() <= 90 * 60:  # direct only
                        out.append((dep, arr, float(v["price"]["total"])))
            return sorted(out)
        except (requests.RequestException, ValueError, KeyError) as e:
            self.errors.append(f"FlixBus {day}: {e}")
            return []
