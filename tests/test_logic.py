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
