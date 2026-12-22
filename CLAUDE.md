# City Break

Personal finder of cheap weekend city breaks from home in Katowice: direct flights from
KTW and KRK that fit around work, priced door to door (flights + getting to the airport).
For the owner only; UI and conversation in Polish, code and comments in English.

## Commands
- Install: `uv sync`
- Scan fares, write `site/trips.json`: `uv run python -m citybreak.run` (full: ~10 min on Actions; `--weeks 3` for a short run; `--quick` = Ryanair only, keeps the rest of the last trips.json, never calls SerpApi)
- Tests (all / one file): `uv run pytest -q` / `uv run pytest tests/test_logic.py -q`
- View the site: `uv run python -m http.server 8765 -d site`, then http://localhost:8765/ (fetch() does not work from file://). `#t=<trip id>` opens a trip's detail.
- Live: GitHub Pages (public repo `Bronek31/city-break`), redeployed on every push; `.github/workflows/scan.yml` rescans daily and commits `site/trips.json`.

## Layout
- `config.toml` - every assumption: work hours, airport buffers, travel times, parking, tolls, fuel, pearl thresholds. Each price carries its source and date; `assumed` marks unconfirmed values.
- `citybreak/windows.py` - free-time windows: weekends + Polish public holidays (`holidays` package), from Fri 16:00 to Mon 08:00
- `citybreak/ryanair.py` - Ryanair fare finder client (`farfnd/v4/roundTripFares`)
- `citybreak/costs.py` - door-to-door access cost and feasibility (car vs public transport)
- `citybreak/extras.py` - airport coordinates (Ryanair routes API) and NBP exchange rates (tables B then A)
- `citybreak/aviasales.py` - other airlines (Wizz Air, LOT, Norwegian...) from the Travelpayouts/Aviasales Data API cache (`TRAVELPAYOUTS_TOKEN`): sample query per month finds routes, then one query per route and month. Ryanair rows are skipped (scanned live).
- `citybreak/live.py` - confirms the best cache-priced trips on Google Flights via SerpApi free plan (`SERPAPI_KEY`): at most `live.daily_checks` a day, refuses a paid plan, drops trips Google does not list, reuses checks for `reuse_days`.
- `citybreak/flixbus.py` - real FlixBus timetable Katowice <-> Port Lotniczy Kraków (unofficial public search API, lazily per day) for the `bus` access mode.
- `citybreak/rail.py` - real train timetable to both airports from the open GTFS of all Polish trains (`mkuran.pl/gtfs/polish_trains.zip`, ~30 MB, cached in `.cache/` for 12 h). Feed covers ~30 days; later days reuse the same weekday of the feed's last week. No fares in GTFS: per-carrier prices in config (assumed).
- `citybreak/notify.py` - Web Push of new pearls (`new_pearls` in trips.json) to phones; secrets `VAPID_PRIVATE_KEY`, `PUSH_PHONE_1/2` (PushSubscription JSON from the site). Public key: `VAPID_PUBLIC` in `site/app.js`.
- `site/manifest.json`, `site/sw.js`, icons - installable PWA, offline fallback, push handler.
- `citybreak/packages.py` - travel-agency last minute: short Itaka packages (lot + hotel) that fit a free window, plus lastminuter.pl / fly4free.pl RSS posts mentioning KTW/KRK
- `citybreak/run.py` - pipeline: windows -> fares -> trips -> transfers -> pearls -> `site/trips.json`
- `citybreak/history.py` - `site/history.json`: per destination and day the cheapest and median checked direct fare (no cache prices, no changes), kept 180 days; drawn in the trip detail ("Historia ceny"). Backfilled from git on 19.12.2026, so it starts 18.12.2026.
- `site/index.html`, `site/style.css`, `site/app.js` - static UI (d3 globe from jsdelivr), reads `trips.json` and `guides/<IATA>.json`
- `site/guides/<IATA>.json` - per-airport city guide written once by agents: target city, airport-to-centre transfer, 2-day plan with prices, budget. Many prices are estimates (`source: null`); the transfer price feeds the door-to-door total.

## Rules of the domain
- Owner and fiancée work from home Mon-Fri 08:00-16:00 and cannot take leave. Leave home after 16:00 on the last workday, be back home by 23:59 on the last free day (Sunday night, not Monday morning). Public holidays (incl. Wigilia) count as free days; no Thursday departures unless Friday is free.
- Default 2 people (`search.adults`); Ryanair prices are scanned for 2 and scaled in the UI for other counts.
- Direct flights only.
- "Pearl" = door-to-door total under `pearl.max_total_pln`, at least `min_hours_on_site` on site, and flights at most `max_vs_median` of the usual flight price for that destination (median of flight prices over the scan). A destination with fewer than 3 trips cannot be a pearl ("brak porównania"): a pearl must prove it is cheaper than usual. The price cap is re-checked in the UI for the chosen number of people.
- `hours_on_site` = landing to return departure, minus the transfer both ways and the destination airport buffers (`airport_buffer`). `leave_centre` is when to leave the city for the return flight; the UI warns when it is before 05:30. The UI shows "zwykle X zł, teraz Y zł" for each pearl.
- Access modes per airport: car (fuel, parking, A4 toll to KRK), public (assumed AP bus to KTW), train (GTFS timetable: Katowice -> Pyrzowice Lotnisko, Katowice -> Kraków Główny -> Kraków Lotnisko; replaces the assumed KRK train), bus (FlixBus timetable to KRK). Waits at the airport and rides are capped (`max_wait_h`, `max_ride_h`). Each trip takes the cheapest mode that fits leave-home/back-home times.
- Flights with one change (Aviasales cache, exact-date query per window, `[transfers]`): kept only when each way is within `max_travel_h`, door to door within `pearl.max_total_pln` and time on site OK; never a pearl ("przesiadka"), not live-checked.
- Phone alerts (`alert()` in run.py): a new pearl at <= `notify.max_vs_median`, or any checked fare <= `notify.max_flights_pp` per person return with enough time on site.
- Non-Ryanair prices are a cache of other users' searches: `price_source` = `cache` until confirmed (`live`). A cache price cannot make a pearl ("cena niepotwierdzona").
- Last minute = flights leaving in the next 14 days (pearl or not) + Itaka packages that fit a free window (charters fly mid-week, so mostly holiday long weekends) + deal RSS posts.
- Hotels: there is no free legitimate API. Do not scrape Booking and do not invent hotel prices; the site links to Booking with dates and filters.

## Conventions
- New cost or time assumptions go into `config.toml` with a source and date, never as constants in code.
- Keep the request volume to unofficial APIs low (1 s pause between calls). The full scan takes ~10 min on Actions: Ryanair ~50 calls, FlixBus one call per needed day and direction, Aviasales several hundred cheap calls (0.3 s pause), GTFS download ~30 MB.
- Design direction (after an `unslop` pass): night departure board. Ink neutral ramp in `style.css`, Archivo (narrow width for city names), weights 400-600, 4px spacing grid. Gold and the red/blue airmail stripe mark pearls only; nothing else gets the accent. Line icons inline (lucide shapes), no emoji.

## Gotchas
- Ryanair and Google Flights APIs are unofficial: no key, no SLA, can change or block any time.
- `roundTripFares` returns only the cheapest round trip per destination for the given filters, so the scan queries the Friday evening (with a departure-time filter) separately from the free days.
- Ryanair times are local at each airport. Home-side checks use KTW/KRK local time, which is Polish time.
- Wizz Air's own API answers 403; Wizz comes from the Aviasales cache. Google Flights only through SerpApi (no scraping).
- A4 Katowice-Krakow toll (72 zl return) ends after 15.03.2027 - handled by `toll_free_from`.
- The repo may become public (GitHub Pages): never commit the home address or anything more precise than travel times.
- Headless Edge cannot make windows narrower than ~500 px; check mobile layout through a 390 px iframe. Headless rAF is throttled, so the globe intro can be caught mid-rotation in screenshots.
- `hours_on_site` ignores DST changes (accepted).
- Booking.com: ToS forbids scraping, the Demand API needs an affiliate contract; Genius discounts only by manual booking through the link.
- Itaka: no API; `packages.py` reads the JSON in `<script id="__NEXT_DATA__">` of public result pages (robots.txt blocks only /api, /booking). Offer links use `?id%5B0%5D=<rateId>`. Prices are for 2 adults in a double room. If Itaka fails, the scan keeps the previous still-future packages.
- Secrets live only in GitHub Actions (TRAVELPAYOUTS_TOKEN, SERPAPI_KEY, VAPID_PRIVATE_KEY, PUSH_PHONE_1/2). Local runs without them skip other airlines, live checks and push. Claude Code settings deny reading `.env`.
- SerpApi free plan = 250 searches/month; never raise `live.daily_checks` above 8. Actions logs are public: never print a push endpoint or a key.
- `PUSH_PHONE_1: push failed (HTTP 410)` = the subscription died (app or icon removed and added again, permission reset). Turning notifications on in the app is not enough: the new code from the site must replace the `PUSH_PHONE_1` secret. A failed push makes the run red; until 22.12.2026 it stayed green and alerts were lost for 3 days.
- Test push: Actions -> "Scan fares and publish" -> Run workflow with "test_push".
- GitHub may delay or drop scheduled runs (the first one, 19.12.2026, never fired). `scan.yml` has 4 crons; the `gate` job makes the first run of the day a full scan (by `full_scan_at` in trips.json, not `generated_at`, which quick scans rewrite) and the rest quick Ryanair rechecks (~50 Ryanair calls each), to catch one-day sales. SerpApi runs only in the full scan, and `live_spent` in trips.json takes searches already spent today off the budget, so a second full scan (manual run) spends nothing. Gate and scan check out `main`, not the trigger commit, so a queued run sees the previous run's data.
- Pushes: `notified` in trips.json remembers alerted ids for 14 days, so a trip that drops out of one scan and comes back is not pushed twice. The notify job waits for the deploy but runs even if it failed (the deploy is retried once after 90 s; GitHub lost the Pages artifact twice on 21.12.2026, which swallowed an alert). It sends only when the scan committed new data (a blocked scan exits 2 and keeps the old file).
- Not integrated: RegioJet trains / FlixBus to destinations (only long weekends); Travelplanet ToS forbids bots; TUI/Merlinx need contracts; Kiwi Tequila invite-only.
- The Actions scan may be blocked by Ryanair from GitHub IPs; `run.py` exits without writing if it finds fewer than 50 Ryanair trips, and the workflow restores `trips.json` and `history.json` if fewer than 50 trips are left.

## Roadmap
1. Done: Ryanair, KTW+KRK, windows, door-to-door cost, pearls, globe UI, city guides, last minute, daily Actions run + Pages.
2. Done: Wizz Air and other airlines (Aviasales cache + SerpApi live check), FlixBus to KRK, PWA + push, price history, Ryanair rechecks during the day. Next: use history for "usual price" once there are a few weeks of it (owner's call).
3. Trains (RegioJet API has Katowice -> Praha/Wien/Budapest), hotel prices (Xotelo, free, TripAdvisor-based).
