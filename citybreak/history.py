"""Daily price history per destination, kept in site/history.json for the trip detail chart.

One row per destination and day: [day, cheapest flights pp, median pp, trips, outbound date of
the cheapest]. Only checked prices of direct flights count (Ryanair live or Google Flights);
cache prices and one-change fares would be noise. Later scans of the same day (the quick
Ryanair checks) can only lower the day's minimum.
"""
from __future__ import annotations

import json
import statistics
from datetime import date, timedelta
from pathlib import Path

KEEP_DAYS = 180


def day_summary(trips: list[dict]) -> dict[str, list]:
    by: dict[str, list[dict]] = {}
    for t in trips:
        if t.get("stops") or t.get("price_source", "ryanair") == "cache":
            continue
        by.setdefault(t["dest"], []).append(t)
    out = {}
    for dest, ts in by.items():
        best = min(ts, key=lambda t: t["price_flights"])
        prices = [t["price_flights"] for t in ts]
        out[dest] = [round(best["price_flights"], 2), round(statistics.median(prices), 2),
                     len(ts), best["out_dep"][:10]]
    return out


def update(hist: dict | None, trips: list[dict], day: date) -> dict:
    hist = {"dest": {}, **(hist or {})}
    today = day.isoformat()
    for dest, (low, med, n, out) in day_summary(trips).items():
        rows = hist["dest"].setdefault(dest, [])
        if rows and rows[-1][0] == today:
            if rows[-1][1] <= low:            # keep the cheaper one seen earlier today
                low, out = rows[-1][1], rows[-1][4]
            rows[-1] = [today, low, med, n, out]
        else:
            rows.append([today, low, med, n, out])
    cutoff = (day - timedelta(days=KEEP_DAYS)).isoformat()
    hist["dest"] = {d: kept for d, rows in sorted(hist["dest"].items())
                    if (kept := [r for r in rows if r[0] >= cutoff])}
    days = [r[0] for rows in hist["dest"].values() for r in rows]
    hist["since"] = min(days) if days else today
    return hist


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(path: Path, hist: dict) -> None:
    # one destination per line: small diffs in the daily commit
    lines = ",\n".join(f" {json.dumps(d)}: {json.dumps(rows, ensure_ascii=False)}"
                       for d, rows in hist["dest"].items())
    path.write_text(f'{{"since": "{hist["since"]}", "dest": {{\n{lines}\n}}}}\n', encoding="utf-8")
