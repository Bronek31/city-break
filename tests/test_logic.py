from datetime import date, datetime

from citybreak.costs import access_options, hours_on_site, nights, parking_cost
from citybreak.run import load_config
from citybreak.windows import free_windows


def test_plain_weekend_window():
    # Thu 14.01.2027 -> next block is Sat 16 - Sun 17
    w = free_windows(date(2027, 1, 14), 1, "08:00", "16:00")[0]
    assert (w.first_free, w.last_free) == (date(2027, 1, 16), date(2027, 1, 17))
    assert w.leave_home == datetime(2027, 1, 15, 16, 0)
    assert w.back_home == datetime(2027, 1, 18, 8, 0)
    assert not w.is_long


def test_back_home_by_sunday_night():
    w = free_windows(date(2027, 1, 14), 1, "08:00", "16:00", back_home_by="23:59")[0]
    assert w.back_home == datetime(2027, 1, 17, 23, 59)


def test_no_thursday_departure_unless_friday_is_holiday():
    ws = free_windows(date(2026, 12, 28), 1, "08:00", "16:00")
    assert ws[0].leave_home == datetime(2026, 12, 31, 16, 0)  # Fri 1.01 is New Year
    w = free_windows(date(2027, 1, 18), 1, "08:00", "16:00")[0]
    assert w.leave_home == datetime(2027, 1, 22, 16, 0)       # ordinary Friday


def test_holiday_makes_long_weekend():
    # Easter Monday 29.03.2027 is a public holiday -> Sat 27 - Mon 29
    ws = free_windows(date(2027, 3, 25), 1, "08:00", "16:00")
    w = ws[0]
    assert (w.first_free, w.last_free) == (date(2027, 3, 27), date(2027, 3, 29))
    assert w.is_long and w.holiday_names


def test_window_clamped_to_now():
    now = datetime(2027, 1, 15, 19, 30)
    w = free_windows(date(2027, 1, 15), 1, "08:00", "16:00", now=now)[0]
    assert w.leave_home == now


def test_parking_week_rate_caps_days():
    assert parking_cost(3, 39, 139) == 117
    assert parking_cost(5, 39, 139) == 139
    assert parking_cost(9, 39, 139) == 139 + 78
    assert parking_cost(3, 39, 139, [39, 49, 69, 89, 139, 139, 139]) == 69


def test_access_car_and_public_ktw():
    cfg = load_config()
    ktw = cfg["airports"]["KTW"]
    opts = access_options(ktw, cfg, datetime(2027, 1, 15, 18, 20), datetime(2027, 1, 17, 22, 0), 1)
    modes = {o.mode: o for o in opts}
    assert set(modes) == {"car", "public"}
    assert modes["car"].leave_home == datetime(2027, 1, 15, 16, 25)  # 18:20 - 75 - 40 min
    assert modes["public"].cost_per_person == 14.0


def test_krk_toll_disappears_after_march_2027():
    cfg = load_config()
    krk = cfg["airports"]["KRK"]
    before = [o for o in access_options(krk, cfg, datetime(2027, 3, 12, 19), datetime(2027, 3, 14, 20), 1) if o.mode == "car"][0]
    after = [o for o in access_options(krk, cfg, datetime(2027, 3, 19, 19), datetime(2027, 3, 21, 20), 1) if o.mode == "car"][0]
    assert round(before.cost_per_person - after.cost_per_person) == 72


def test_krk_public_not_after_last_train():
    cfg = load_config()
    krk = cfg["airports"]["KRK"]
    opts = access_options(krk, cfg, datetime(2027, 1, 15, 19), datetime(2027, 1, 17, 23, 10), 1)
    assert [o.mode for o in opts] == ["car"]


def test_nights_and_hours():
    assert nights(datetime(2027, 1, 15, 20, 25), datetime(2027, 1, 17, 9, 15)) == 2
    assert nights(datetime(2027, 1, 16, 0, 40), datetime(2027, 1, 17, 9, 15)) == 2  # after midnight
    assert hours_on_site(datetime(2027, 1, 15, 20, 0), datetime(2027, 1, 17, 8, 0)) == 36.0


def test_scan_started_on_saturday_keeps_current_weekend():
    now = datetime(2027, 1, 16, 10, 0)  # Saturday
    w = free_windows(date(2027, 1, 16), 1, "08:00", "16:00", now=now)[0]
    assert (w.first_free, w.last_free) == (date(2027, 1, 16), date(2027, 1, 17))
    assert w.leave_home == now


def test_scan_started_on_christmas_eve_keeps_the_block():
    w = free_windows(date(2026, 12, 25), 1, "08:00", "16:00", now=datetime(2026, 12, 25, 9))[0]
    assert (w.first_free, w.last_free) == (date(2026, 12, 24), date(2026, 12, 27))


def test_car_parking_counts_started_24h_from_entry():
    cfg = load_config()
    ktw = cfg["airports"]["KTW"]
    # Fri 20:00 -> Sun 08:00: in the car park Fri 18:45 -> Sun 08:30 = 37.75 h -> 2 days
    car = [o for o in access_options(ktw, cfg, datetime(2027, 1, 15, 20), datetime(2027, 1, 17, 8), 1) if o.mode == "car"][0]
    assert "parking 2 doby 49 zł" in car.detail  # official 2-day tier


def test_pairs_skip_combinations_too_short_for_a_pearl():
    from citybreak.run import pair_days
    w = free_windows(date(2027, 1, 14), 1, "08:00", "16:00")[0]
    earliest = datetime(2027, 1, 15, 17, 55)
    assert pair_days(earliest, w) == [date(2027, 1, 15), date(2027, 1, 16)]
    assert pair_days(earliest, w, after=date(2027, 1, 15)) == [date(2027, 1, 16), date(2027, 1, 17)]


def test_package_fits_only_free_time():
    from citybreak.packages import fits
    from citybreak.run import load_config
    cfg = load_config()
    ws = free_windows(date(2026, 12, 28), 2, "08:00", "16:00", back_home_by="23:59")  # 1-3 Jan: Fri holiday + weekend
    ktw = cfg["airports"]["KTW"]
    ok = {"out_date": "2027-01-01", "in_date": "2027-01-03",
          "out_dep": datetime(2027, 1, 1, 13, 10), "in_arr": datetime(2027, 1, 3, 16, 55)}
    w, sure = fits(ok, ws, ktw, cfg)
    assert w and w.first_free == date(2027, 1, 1) and sure
    monday = dict(ok, in_date="2027-01-04", in_arr=datetime(2027, 1, 4, 10, 0))
    assert fits(monday, ws, ktw, cfg)[0] is None
    thursday_morning = dict(ok, out_date="2026-12-31", out_dep=datetime(2026, 12, 31, 9, 0))
    assert fits(thursday_morning, ws, ktw, cfg)[0] is None
    unknown_hours = dict(ok, out_dep=None, in_arr=None)
    w, sure = fits(unknown_hours, ws, ktw, cfg)
    assert w and not sure


def test_hours_on_site_subtract_destination_buffers_and_transfer():
    from citybreak.ryanair import Fare
    from citybreak.run import build_trip
    cfg = load_config()
    w = free_windows(date(2027, 1, 18), 1, "08:00", "16:00", back_home_by="23:59")[0]  # 23-24 Jan
    f = Fare(carrier="FR", origin="KRK", dest="NCL", city="Newcastle", country="UK",
             out_dep=datetime(2027, 1, 22, 21, 55), out_arr=datetime(2027, 1, 22, 23, 35),
             in_dep=datetime(2027, 1, 24, 6, 25), in_arr=datetime(2027, 1, 24, 9, 55),
             price_out=150, price_in=157, flights=("FR451", "FR450"))
    t = build_trip(f, cfg["airports"]["KRK"], cfg, w, {"NCL": {"pln": 26.5, "minutes": 25, "how": "metro", "target_city": "Newcastle"}})
    # 30 h 50 min between flights - 2 x 25 min transfer - 30 + 75 min airport buffers = 28.2 h
    assert t["hours_on_site"] == 28.2
    assert t["leave_centre"] == "2027-01-24T04:45:00"


def _ref():
    return {"airports": {"DTM": {"code": "DTM", "name": "Dortmund Airport", "city_code": "DTM",
                                 "country_code": "DE", "time_zone": "Europe/Berlin", "flightable": True,
                                 "coordinates": {"lat": 51.5, "lon": 7.6}},
                         "KEF": {"code": "KEF", "name": "Keflavik", "city_code": "REK", "country_code": "IS",
                                 "time_zone": "Atlantic/Reykjavik", "flightable": True,
                                 "coordinates": {"lat": 64.0, "lon": -22.6}}},
            "cities": {"DTM": {"name": "Dortmund"}, "REK": {"name": "Reykjavík"}},
            "countries": {"DE": "Niemcy", "IS": "Islandia"}, "airlines": {"W6": "Wizz Air"}}


def test_cached_fare_local_times_and_total_price():
    from citybreak.aviasales import to_fare
    x = {"origin": "KTW", "destination": "REK", "destination_airport": "KEF", "airline": "W6",
         "flight_number": "1167", "departure_at": "2027-01-16T06:00:00+01:00",
         "return_at": "2027-01-21T20:10:00Z", "price": 339, "transfers": 0, "return_transfers": 0,
         "duration_to": 270, "duration_back": 245}
    f = to_fare(x, _ref(), 2)
    assert (f.carrier, f.dest, f.city, f.flights[0]) == ("Wizz Air", "KEF", "Reykjavík", "W61167")
    assert f.out_arr == datetime(2027, 1, 16, 9, 30)      # 06:00 CET + 4h30 = 10:30 CET = 09:30 Iceland
    assert f.in_dep == datetime(2027, 1, 21, 20, 10)
    assert f.in_arr == datetime(2027, 1, 22, 1, 15)       # 20:10 UTC + 4h05 = 00:15 UTC = 01:15 PL
    assert f.price == 678                                 # one passenger price x 2 people
    assert to_fare({**x, "airline": "FR"}, _ref(), 2) is None
    assert to_fare({**x, "transfers": 1}, _ref(), 2) is None


def test_live_check_matches_exact_outbound_and_return(monkeypatch):
    from citybreak import live
    t = {"origin": "KTW", "dest": "DTM", "out_dep": "2027-02-05T18:05:00", "in_dep": "2027-02-07T20:25:00",
         "flights": ["W61095", ""]}
    outbound = {"other_flights": [
        {"price": 676, "departure_token": "a", "flights": [{"flight_number": "W6 1091", "departure_airport": {"time": "2027-02-05 06:15"}}]},
        {"price": 716, "departure_token": "b", "flights": [{"flight_number": "W6 1095", "departure_airport": {"time": "2027-02-05 18:05"}}]}]}
    returns = {"best_flights": [
        {"price": 716, "flights": [{"flight_number": "W6 1092", "departure_airport": {"time": "2027-02-07 09:00"}}]},
        {"price": 802, "flights": [{"flight_number": "W6 1096", "departure_airport": {"time": "2027-02-07 20:25"}}]}]}

    class R:
        def __init__(self, d): self.d = d
        def raise_for_status(self): pass
        def json(self): return self.d

    class S:
        def get(self, url, params=None, **k):
            return R(returns if params.get("departure_token") == "b" else outbound if "departure_token" not in params else {})
    monkeypatch.setenv("SERPAPI_KEY", "x")
    assert live.check(t, 2, S()) == (802.0, "W61096")     # the evening return, not the cheap morning one
    assert live.check({**t, "flights": ["W69999", ""]}, 2, S()) is None

    class NoResults:
        def get(self, *a, **k): return R({"error": "Google Flights hasn't returned any results for this query."})
    assert live.check(t, 2, NoResults()) is None


def test_notification_texts():
    from citybreak.notify import messages
    t = {"id": "KRK-BGY-1", "city": "Bergamo", "out_dep": "2027-02-12T22:05:00", "in_dep": "2027-02-14T10:30:00",
         "total": 272.0, "vs_median": 0.59, "median_n": 6, "pearl": True}
    m = messages({"trips": [t], "new_pearls": ["KRK-BGY-1"], "scanned_for": 2})
    assert m == [{"title": "Perełka: Bergamo", "body": "12.02–14.02, 544 zł za 2 osoby od drzwi do drzwi, 41% taniej niż zwykle",
                  "url": "https://bronek31.github.io/city-break/#t=KRK-BGY-1", "tag": "KRK-BGY-1"}]
    many = messages({"trips": [{**t, "id": str(i)} for i in range(5)], "new_pearls": [str(i) for i in range(5)]})
    assert len(many) == 1 and many[0]["title"] == "5 nowych okazji"


def test_bus_to_krakow_airport_uses_timetable():
    cfg = load_config()
    krk = cfg["airports"]["KRK"]

    class FakeBus:
        def rides(self, direction, day):
            if direction == "there" and day == date(2027, 1, 22):
                return [(datetime(2027, 1, 22, 16, 15), datetime(2027, 1, 22, 17, 10), 34.99),
                        (datetime(2027, 1, 22, 19, 15), datetime(2027, 1, 22, 20, 15), 34.99)]
            if direction == "back" and day == date(2027, 1, 24):
                return [(datetime(2027, 1, 24, 10, 0), datetime(2027, 1, 24, 11, 0), 34.99)]
            return []
    bus = [o for o in access_options(krk, cfg, datetime(2027, 1, 22, 21, 55), datetime(2027, 1, 24, 9, 30), 2, FakeBus())
           if o.mode == "bus"][0]
    assert bus.leave_home == datetime(2027, 1, 22, 18, 45)   # 19:15 coach (arrives 20:15 <= 21:55 - 75 min) - 30 min
    assert bus.back_home == datetime(2027, 1, 24, 11, 30)
    assert bus.cost_per_person == 69.98
    # a 06:00 flight would need the last coach of the evening before: hours at the airport -> no bus option
    early = access_options(krk, cfg, datetime(2027, 1, 23, 6, 0), datetime(2027, 1, 24, 9, 30), 2, FakeBus())
    assert "bus" not in [o.mode for o in early]


def test_month_pairs_cover_new_year():
    from citybreak.aviasales import months
    w = free_windows(date(2026, 12, 28), 1, "08:00", "16:00", back_home_by="23:59")[0]
    assert ("2026-12", "2027-01") in months([w])


def test_alert_for_big_drops_and_sale_fares():
    from citybreak.run import alert
    cfg = load_config()
    assert alert({"pearl": True, "vs_median": 0.55, "price_flights": 300, "not_pearl_because": []}, cfg)
    assert not alert({"pearl": True, "vs_median": 0.7, "price_flights": 300, "not_pearl_because": []}, cfg)
    sale = {"pearl": False, "vs_median": 0.9, "price_flights": 120, "not_pearl_because": ["brak porównania"]}
    assert alert(sale, cfg)
    assert not alert({**sale, "not_pearl_because": ["za krótko na miejscu"]}, cfg)


def test_train_to_krakow_airport_from_timetable():
    cfg = load_config()
    krk = cfg["airports"]["KRK"]

    class FakeRail:
        def journeys(self, a, b, via, day):
            if a == "Katowice" and day == date(2027, 1, 22):
                return [[(datetime(2027, 1, 22, 17, 0), datetime(2027, 1, 22, 18, 10), "PR"),
                         (datetime(2027, 1, 22, 18, 25), datetime(2027, 1, 22, 18, 43), "KML")]]
            if a == "Kraków Lotnisko" and day == date(2027, 1, 24):
                return [[(datetime(2027, 1, 24, 10, 20), datetime(2027, 1, 24, 10, 38), "KML"),
                         (datetime(2027, 1, 24, 10, 50), datetime(2027, 1, 24, 12, 5), "IC")]]
            return []
    opts = access_options(krk, cfg, datetime(2027, 1, 22, 20, 30), datetime(2027, 1, 24, 9, 40), 2, None, FakeRail())
    modes = [o.mode for o in opts]
    assert "public" not in modes                       # replaced by the real timetable
    tr = [o for o in opts if o.mode == "train"][0]
    assert tr.leave_home == datetime(2027, 1, 22, 16, 35)
    assert tr.back_home == datetime(2027, 1, 24, 12, 30)
    assert tr.cost_per_person == 22 + 20 + 39 + 20


def test_one_change_ryanair_from_cache_is_cache_priced():
    from citybreak.aviasales import to_fare
    x = {"origin": "KTW", "destination": "DTM", "destination_airport": "DTM", "airline": "FR", "flight_number": "1",
         "departure_at": "2027-02-05T18:00:00+01:00", "return_at": "2027-02-07T16:00:00+01:00", "price": 60,
         "transfers": 1, "return_transfers": 1, "duration_to": 240, "duration_back": 240}
    f = to_fare(x, _ref(), 2, 1, 360)
    assert f.source == "cache" and f.stops == 1


def test_direct_train_has_no_airport_leg_fare():
    cfg = load_config()
    krk = cfg["airports"]["KRK"]

    class FakeRail:
        def journeys(self, a, b, via, day):
            if a == "Katowice" and day == date(2027, 1, 22):
                return [[(datetime(2027, 1, 22, 17, 0), datetime(2027, 1, 22, 18, 30), "KML")]]
            if a == "Kraków Lotnisko" and day == date(2027, 1, 24):
                return [[(datetime(2027, 1, 24, 10, 20), datetime(2027, 1, 24, 11, 50), "KML")]]
            return []
    tr = [o for o in access_options(krk, cfg, datetime(2027, 1, 22, 20, 30), datetime(2027, 1, 24, 9, 40), 2, None, FakeRail())
          if o.mode == "train"][0]
    assert tr.cost_per_person == 44 and "przesiadka" not in tr.detail


def test_history_keeps_cheapest_of_the_day_and_skips_cache_and_changes():
    from citybreak.history import KEEP_DAYS, update
    t = lambda price, src="ryanair", stops=0, d="2027-01-15T18:00": {
        "dest": "BGY", "price_flights": price, "price_source": src, "stops": stops, "out_dep": d}
    h = update({}, [t(200), t(150, d="2027-02-05T19:00"), t(90, "cache"), t(80, stops=1)], date(2026, 12, 19))
    assert h["dest"]["BGY"] == [["2026-12-19", 150, 175, 2, "2027-02-05"]]
    h = update(h, [t(170)], date(2026, 12, 19))           # a quick scan the same day cannot raise the minimum
    assert h["dest"]["BGY"][-1][1] == 150 and h["dest"]["BGY"][-1][4] == "2027-02-05"
    h = update(h, [t(120, "live")], date(2026, 12, 20))
    assert [r[1] for r in h["dest"]["BGY"]] == [150, 120]
    h = update(h, [t(130)], date(2027, 7, 1))             # December rows are older than KEEP_DAYS
    assert [r[0] for r in h["dest"]["BGY"]] == ["2027-07-01"] and h["since"] == "2027-07-01"
    assert KEEP_DAYS == 180


def test_quick_scan_keeps_other_airlines_still_ahead():
    from citybreak.run import carried_over
    w = free_windows(date(2027, 1, 14), 1, "08:00", "16:00", back_home_by="23:59")
    base = {"window": {"from": "2027-01-16"}, "leave_home": "2027-01-15T17:00"}
    prev = {"trips": [{**base, "id": "r", "price_source": "ryanair"},
                      {**base, "id": "w", "price_source": "live"},
                      {**base, "id": "c", "price_source": "cache", "stops": 1},
                      {**base, "id": "gone", "price_source": "cache", "window": {"from": "2027-01-09"}}]}
    kept = carried_over(prev, w, datetime(2027, 1, 14, 12, 0))
    assert [t["id"] for t in kept] == ["w", "c"]
    assert carried_over(prev, w, datetime(2027, 1, 15, 18, 0)) == []   # already had to leave home


def test_flapping_trip_is_not_pushed_twice():
    from citybreak.run import notifications
    cfg = load_config()
    sale = {"id": "KRK-BGY-x", "pearl": False, "vs_median": 0.9, "price_flights": 99, "not_pearl_because": []}
    new, seen = notifications([sale], {}, cfg, date(2026, 12, 19))
    assert new == ["KRK-BGY-x"]
    # missing at noon, back in the evening: no second push
    new, seen = notifications([], {"trips": [sale], "notified": seen}, cfg, date(2026, 12, 19))
    new, seen = notifications([sale], {"trips": [], "notified": seen}, cfg, date(2026, 12, 19))
    assert new == []
    new, _ = notifications([sale], {"trips": [], "notified": seen}, cfg, date(2027, 1, 10))
    assert new == ["KRK-BGY-x"]                                         # forgotten after NOTIFIED_DAYS


def test_merge_airports_keeps_other_airline_destinations():
    from citybreak.run import merge_airports
    old = {"WAW": {"name": "x", "from": ["KRK"]}, "BGY": {"name": "Bergamo", "from": ["KTW"]}}
    new = {"BGY": {"name": "Bergamo", "from": ["KRK"]}}
    m = merge_airports(old, new)
    assert m["WAW"]["from"] == ["KRK"] and m["BGY"]["from"] == ["KTW", "KRK"]


def test_second_full_scan_the_same_day_spends_no_more_serpapi(monkeypatch):
    from citybreak import live
    cfg = load_config()
    calls = []
    monkeypatch.setattr(live, "key", lambda: "k")
    monkeypatch.setattr(live, "searches_left", lambda s: 200)
    monkeypatch.setattr(live, "check", lambda t, a, s: calls.append(t["id"]) or None)
    trips = [{"id": str(i), "price_source": "cache", "hours_on_site": 40, "total": 300 + i, "stops": 0}
             for i in range(10)]
    today = date.today().isoformat()
    _, _, spent = live.confirm([dict(t) for t in trips], {}, cfg, None, [])
    assert spent == {"date": today, "searches": cfg["live"]["daily_checks"]}
    calls.clear()
    _, _, spent = live.confirm([dict(t) for t in trips], {"live_spent": spent}, cfg, None, [])
    assert calls == [] and spent["searches"] == cfg["live"]["daily_checks"]


def test_alert_still_on_keeps_its_memory_fresh():
    from citybreak.run import notifications
    cfg = load_config()
    sale = {"id": "x", "pearl": False, "vs_median": 0.9, "price_flights": 99, "not_pearl_because": []}
    _, seen = notifications([sale], {}, cfg, date(2027, 1, 1))
    _, seen = notifications([sale], {"trips": [sale], "notified": seen}, cfg, date(2027, 1, 20))
    assert seen["x"] == "2027-01-20"
    new, _ = notifications([sale], {"trips": [], "notified": seen}, cfg, date(2027, 1, 21))  # flapped out and back
    assert new == []
