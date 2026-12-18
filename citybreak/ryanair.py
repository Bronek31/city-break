"""Ryanair public fare finder (the API behind ryanair.com's fare finder).

Unofficial: no key, no SLA, may change without notice. Keep request volume low.
roundTripFares returns the cheapest round trip per destination for the given filters.
"""
from __future__ import annotations

import time as _time
from dataclasses import dataclass
from datetime import date, datetime

import requests

URL = "https://services-api.ryanair.com/farfnd/v4/roundTripFares"
HEADERS = {"User-Agent": "Mozilla/5.0 (city-break personal fare watcher)"}
PAUSE_S = 1.0


@dataclass(frozen=True)
class Fare:
    carrier: str
    origin: str
    dest: str
    city: str
    country: str
    out_dep: datetime
    out_arr: datetime
    in_dep: datetime
    in_arr: datetime
    price_out: float
    price_in: float
    flights: tuple[str, str]
    stops: int = 0            # changes per direction (0 = direct)
    source: str = "ryanair"   # "ryanair" = live fare finder, "cache" = Aviasales users' searches

    @property
    def price(self) -> float:
        return round(self.price_out + self.price_in, 2)


def round_trips(origin: str, out_from: date, out_to: date, in_from: date, in_to: date,
                *, out_time_from: str = "00:00", currency: str = "PLN", adults: int = 1,
                session: requests.Session | None = None,
                errors: list[str] | None = None) -> list[Fare]:
    """Raises requests.RequestException / ValueError when the whole call fails;
    a single malformed fare is skipped and noted in `errors`."""
    params = {
        "departureAirportIataCode": origin,
        "market": "pl-pl", "language": "pl", "currency": currency,
        "adultPaxCount": adults,
        "outboundDepartureDateFrom": out_from.isoformat(),
        "outboundDepartureDateTo": out_to.isoformat(),
        "inboundDepartureDateFrom": in_from.isoformat(),
        "inboundDepartureDateTo": in_to.isoformat(),
        "outboundDepartureTimeFrom": out_time_from,
        "outboundDepartureTimeTo": "23:59",
    }
    s = session or requests.Session()
    r = s.get(URL, params=params, headers=HEADERS, timeout=30)
    _time.sleep(PAUSE_S)
    r.raise_for_status()
    out: list[Fare] = []
    for x in r.json().get("fares", []):
        try:
            out.append(_parse(x))
        except (KeyError, TypeError, ValueError) as e:
            if errors is not None:
                errors.append(f"{origin}: skipped malformed fare ({type(e).__name__}: {e})")
    return out


def _parse(x: dict) -> Fare:
    o, i = x["outbound"], x["inbound"]
    ts = datetime.fromisoformat
    return Fare(
        carrier="Ryanair",
        origin=o["departureAirport"]["iataCode"],
        dest=o["arrivalAirport"]["iataCode"],
        city=o["arrivalAirport"]["city"]["name"],
        country=o["arrivalAirport"]["countryName"],
        out_dep=ts(o["departureDate"]), out_arr=ts(o["arrivalDate"]),
        in_dep=ts(i["departureDate"]), in_arr=ts(i["arrivalDate"]),
        price_out=o["price"]["value"], price_in=i["price"]["value"],
        flights=(o.get("flightNumber", ""), i.get("flightNumber", "")),
    )
