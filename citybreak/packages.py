"""Travel-agency last minute: short Itaka packages and deal-site RSS (lastminuter, fly4free).

Itaka has no public API. Its public result pages carry the offer list as JSON in
<script id="__NEXT_DATA__">; we read only those pages (robots.txt blocks /api, not
results), a few per day with a pause. Structure is unofficial and may change.
"""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from html import unescape
from urllib.parse import unquote

import requests

from .windows import Window

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "pl-PL,pl;q=0.9"}
ITAKA = "https://www.itaka.pl"
ITAKA_ORIGINS = {"KTW": "z-katowic", "KRK": "z-krakowa"}
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
HREF = re.compile(r'href="(/[^"]+,([A-Z0-9]+)/\?id(?:%5B0%5D)?=([^"&]+))')


def _dt(day: str, hm: str | None) -> datetime | None:
    """Itaka gives local time with offset, e.g. '14:20:00+01:00'; keep the local wall time."""
    if not hm:
        return None
    return datetime.fromisoformat(f"{day}T{hm[:8]}")


def parse_itaka(html: str) -> tuple[int, list[dict]]:
    m = NEXT_DATA.search(html)
    if not m:
        raise ValueError("no __NEXT_DATA__ on the page")
    d = json.loads(m.group(1))
    q = d["props"]["pageProps"]["initialQueryState"]["queries"][0]
    rates = q["state"]["data"]["main"]["multiRoomRates"]
    links, by_sid = {}, {}
    for path, sid, rid in HREF.findall(html):
        links.setdefault(unquote(unquote(rid)), ITAKA + unescape(path))
        by_sid.setdefault(sid, ITAKA + path.split("?")[0])
    out = []
    for o in rates["list"]:
        try:
            flights = [s for s in o["segments"] if s["type"] == "flight"]
            hotel = next((s for s in o["segments"] if s["type"] == "hotel"), {})
            pg = o["participantGroups"][0]
            adult = next(p for p in pg["participants"] if p["type"] == "adult")
            fees = sum(a["amount"] for a in adult.get("additionalPayments", []))
            out.append({
                "supplier": "Itaka",
                "title": hotel.get("content", {}).get("title") or flights[0]["destination"]["title"],
                "dest": flights[0]["destination"]["title"],
                "kind": o.get("rateType"),
                "nights": o["duration"]["nights"],
                "out_date": flights[0]["beginDate"],
                "out_dep": _dt(flights[0]["beginDate"], flights[0].get("beginTime")),
                "in_date": flights[-1]["endDate"] or flights[-1]["beginDate"],
                "in_arr": _dt(flights[-1]["endDate"] or flights[-1]["beginDate"], flights[-1].get("endTime")),
                "price_pp": (adult["price"] + fees) / 100,
                "catalog_pp": (adult.get("baseCatalogPrice", adult["price"]) + fees) / 100,
                "lowest_30d_pp": (pg["omnibusFirstAdultPrice"] + fees) / 100 if pg.get("omnibusFirstAdultPrice") else None,
                "meal": (hotel.get("participantGroups") or [{}])[0].get("meal", {}).get("title"),
                "photo": ((hotel.get("content", {}).get("photos") or {}).get("gallery") or [None])[0],
                "url": links.get(pg.get("rateId")) or by_sid.get(o.get("supplierObjectId")),
            })
        except (KeyError, IndexError, StopIteration, TypeError, ValueError):
            continue
    return rates.get("ratesCount", 0), out


def fits(p: dict, windows: list[Window], origin_cfg: dict, cfg: dict) -> tuple[Window | None, bool]:
    """Which free window the package fits in; second value says the hours are confirmed."""
    travel = min(origin_cfg["car"]["minutes"], origin_cfg["public"]["minutes"])
    before = timedelta(minutes=cfg["airport_buffer"]["before_departure_min"] + travel)
    after = timedelta(minutes=cfg["airport_buffer"]["after_arrival_min"] + travel)
    out_d, in_d = date.fromisoformat(p["out_date"]), date.fromisoformat(p["in_date"])
    for w in windows:
        if not (w.first_free - timedelta(days=1) <= out_d <= w.last_free and in_d <= w.last_free):
            continue
        if p["out_dep"] and p["in_arr"]:
            if p["out_dep"] - before >= w.leave_home and p["in_arr"] + after <= w.back_home:
                return w, True
        elif out_d >= w.first_free:          # hours unknown: whole trip on free days
            return w, False
    return None, False


def itaka(windows: list[Window], cfg: dict, s: requests.Session, errors: list[str],
          pages: int = 8, max_nights: int = 4) -> list[dict]:
    found: dict[str, dict] = {}
    for origin, slug in ITAKA_ORIGINS.items():
        for page in range(1, pages + 1):
            url = f"{ITAKA}/last-minute/{slug}/?durationMin=1&durationMax={max_nights}&page={page}"
            try:
                r = s.get(url, headers=UA, timeout=30)
                r.raise_for_status()
                total, offers = parse_itaka(r.text)
            except (requests.RequestException, ValueError, KeyError) as e:
                errors.append(f"Itaka {origin} p{page}: {e}")
                break
            fallback = f"{ITAKA}/last-minute/{slug}/?durationMin=1&durationMax={max_nights}"
            for p in offers:
                p["url"] = p["url"] or fallback
            for p in offers:
                if p["nights"] > max_nights:
                    continue
                w, sure = fits(p, windows, cfg["airports"][origin], cfg)
                if not w:
                    continue
                key = f"{origin}-{p['title']}-{p['out_date']}-{p['in_date']}"
                p.update(origin=origin, window={"from": w.first_free.isoformat(), "to": w.last_free.isoformat()},
                         hours_confirmed=sure,
                         out_dep=p["out_dep"] and p["out_dep"].isoformat(timespec="minutes"),
                         in_arr=p["in_arr"] and p["in_arr"].isoformat(timespec="minutes"))
                if key not in found or p["price_pp"] < found[key]["price_pp"]:
                    found[key] = p
            time.sleep(1.5)
            if page * 15 >= total:
                break
    return sorted(found.values(), key=lambda p: p["price_pp"])


RSS = [("lastminuter.pl", "https://www.lastminuter.pl/feed/"),
       ("fly4free.pl", "https://www.fly4free.pl/feed/")]
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
HOME_AIRPORTS = re.compile(r"Katowic|Pyrzowic|Krak[oó]w|Krakow|Balic", re.I)
WEEKEND = re.compile(r"weekend|city ?break|2 noce|3 noce|\b[23]-dniow|sylwest", re.I)
LONG = re.compile(r"tydzień|tygodni|6-8 dni|9-15 dni|7 nocy|\b[7-9] dni\b|1[0-4] dni", re.I)


EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")


def deal_feeds(s: requests.Session, errors: list[str]) -> list[dict]:
    """Deal-site posts that mention a departure from Katowice or Krakow."""
    out = []
    for name, url in RSS:
        try:
            r = s.get(url, headers=UA, timeout=30)
            r.raise_for_status()
            root = ET.fromstring(r.content)
        except (requests.RequestException, ET.ParseError) as e:
            errors.append(f"{name}: {e}")
            continue
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            cats = [c.text or "" for c in it.findall("category")]
            body = re.sub(r"<[^>]+>", " ", it.findtext(CONTENT) or it.findtext("description") or "")
            text = " ".join([title, " ".join(cats), body])
            if not HOME_AIRPORTS.search(text):
                continue
            out.append({
                "source": name, "title": EMOJI.sub("", unescape(title)).replace("  ", " ").strip(), "url": it.findtext("link"),
                "published": it.findtext("pubDate"),
                "weekend": bool(WEEKEND.search(text)),
                "long": bool(LONG.search(" ".join([title, " ".join(cats)]))),
            })
        time.sleep(1)
    return out
