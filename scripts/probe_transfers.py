"""Temporary: where are one-change flights lost? Travelpayouts only, no SerpApi."""
import os, sys, collections
from datetime import date, datetime
import requests
sys.path.insert(0, ".")
from citybreak import aviasales, run
from citybreak.windows import free_windows
cfg = run.load_config()
ws = free_windows(date.today(), cfg["search"]["weeks_ahead"], cfg["work"]["start"], cfg["work"]["end"], now=datetime.now(), back_home_by=cfg["work"]["back_home_by"])
s = requests.Session()
ref = aviasales.reference(s)
tc = cfg["transfers"]
c = collections.Counter()
for origin in cfg["airports"]:
    for w in ws:
        for out_d in (w.first_free.fromordinal(w.first_free.toordinal() - 1), w.first_free):
            rows = aviasales.fetch(origin, (out_d.isoformat(), w.last_free.isoformat()), s, direct=False)
            c["rows"] += len(rows)
            for x in rows:
                if not (x.get("transfers") or x.get("return_transfers")):
                    continue
                c["with change"] += 1
                f = aviasales.to_fare(x, ref, 2, tc["max_stops"], 60 * tc["max_travel_h"])
                if not f:
                    c["to_fare rejects"] += 1; continue
                t = run.build_trip(f, cfg["airports"][origin], cfg, w, {})
                if not t:
                    c["no window fit"] += 1; continue
                if t["total"] > cfg["pearl"]["max_total_pln"]:
                    c["too expensive"] += 1; continue
                if t["hours_on_site"] < cfg["pearl"]["min_hours_on_site"]:
                    c["too short"] += 1; continue
                c["KEPT"] += 1
                print("kept", origin, f.city, f.out_dep, f.in_dep, f.price, t["total"])
print(dict(c))
