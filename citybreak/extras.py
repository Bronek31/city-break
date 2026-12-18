"""Reference data refreshed with every scan: airport coordinates and exchange rates."""
from __future__ import annotations

import time

import requests

ROUTES_URL = "https://www.ryanair.com/api/views/locate/searchWidget/routes/pl/airport/{code}"
NBP_URL = "https://api.nbp.pl/api/exchangerates/tables/{table}/?format=json"
HEADERS = {"User-Agent": "Mozilla/5.0 (city-break personal fare watcher)"}
# Currencies pegged or replaced by the euro, not quoted by NBP
EUR_PEGGED = {"BGN": 1 / 1.95583}


def airports(origins: dict, s: requests.Session) -> dict:
    """IATA -> {name, country, lat, lon, from: [origins]} for every Ryanair route from our airports."""
    out: dict[str, dict] = {}
    for code in origins:
        r = s.get(ROUTES_URL.format(code=code), headers=HEADERS, timeout=30)
        time.sleep(1)
        r.raise_for_status()
        for route in r.json():
            a = route["arrivalAirport"]
            c = a.get("coordinates") or {}
            e = out.setdefault(a["code"], {
                "name": a["name"].strip(), "country": (a.get("country") or {}).get("name", ""),
                "lat": c.get("latitude"), "lon": c.get("longitude"), "from": []})
            e["from"].append(code)
    return out


def origin_coords() -> dict:
    return {"KTW": {"name": "Katowice", "lat": 50.4743, "lon": 19.08},
            "KRK": {"name": "Kraków", "lat": 50.0777, "lon": 19.7848}}


def rates(s: requests.Session) -> dict:
    """PLN value of 1 unit of each currency (NBP mid rates, tables A and B)."""
    out = {"PLN": 1.0}
    date = None
    for table in ("B", "A"):  # A last so its (daily) rates win where both exist
        r = s.get(NBP_URL.format(table=table), timeout=30)
        r.raise_for_status()
        t = r.json()[0]
        date = date or t["effectiveDate"]
        if table == "A":
            date = t["effectiveDate"]
        for x in t["rates"]:
            out[x["code"]] = x["mid"]
    for code, eur in EUR_PEGGED.items():
        out.setdefault(code, round(out["EUR"] * eur, 4))
    return {"date": date, "pln": out}
