"""One-off check: does the Travelpayouts Data API have direct non-Ryanair fares from KTW/KRK?
Reads TRAVELPAYOUTS_TOKEN from the environment, prints only counts and fares."""
import os, time, requests

H = {"X-Access-Token": os.environ["TRAVELPAYOUTS_TOKEN"], "Accept-Encoding": "gzip"}
U = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
for o, d in [("KTW", None), ("KRK", None), ("KTW", "BCN"), ("KTW", "LTN"), ("KTW", "DTM"), ("KTW", "KEF"), ("KTW", "LCA")]:
    for month in ["2027-01", "2027-02"]:
        p = dict(origin=o, departure_at=month, return_at=month, direct="true", sorting="price",
                 currency="pln", limit=1000, one_way="false")
        if d:
            p["destination"] = d
        r = requests.get(U, params=p, headers=H, timeout=20)
        if r.status_code != 200:
            print(o, d, month, "HTTP", r.status_code, r.text[:200]); continue
        data = r.json().get("data", [])
        air = {}
        for x in data:
            air[x.get("airline")] = air.get(x.get("airline"), 0) + 1
        print(f"{o}->{d or '*'} {month}: {len(data)} offers, airlines {air}")
        for x in [x for x in data if x.get("airline") != "FR"][:4]:
            print("   ", {k: x.get(k) for k in ("airline", "flight_number", "destination", "departure_at", "return_at", "price", "transfers", "return_transfers", "duration_to", "duration_back")})
        time.sleep(1)
