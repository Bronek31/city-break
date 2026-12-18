# City Break

Personal finder of cheap weekend city breaks from home in Katowice: direct flights from
KTW and KRK that fit around work, priced door to door (flights + getting to the airport).
For the owner only; UI and conversation in Polish, code and comments in English.

## Commands
- Install: `uv sync`
- Scan fares, write `site/trips.json`: `uv run python -m citybreak.run` (about 1 min for 12 weeks; `--weeks 3` for a quick run)
- Tests (all / one file): `uv run pytest -q` / `uv run pytest tests/test_logic.py -q`
- View the site: `uv run python -m http.server 8765 -d site`, then http://localhost:8765/ (fetch() does not work from file://). `#t=<trip id>` opens a trip's detail.
- Live: GitHub Pages (public repo `Bronek31/city-break`), redeployed on every push; `.github/workflows/scan.yml` rescans daily and commits `site/trips.json`.

## Layout
- `config.toml` - every assumption: work hours, airport buffers, travel times, parking, tolls, fuel, pearl thresholds. Each price carries its source and date; `assumed` marks unconfirmed values.
- `citybreak/windows.py` - free-time windows: weekends + Polish public holidays (`holidays` package), from Fri 16:00 to Mon 08:00
- `citybreak/ryanair.py` - Ryanair fare finder client (`farfnd/v4/roundTripFares`)
- `citybreak/costs.py` - door-to-door access cost and feasibility (car vs public transport)
- `citybreak/extras.py` - airport coordinates (Ryanair routes API) and NBP exchange rates (tables B then A)
- `citybreak/packages.py` - travel-agency last minute: short Itaka packages (lot + hotel) that fit a free window, plus lastminuter.pl / fly4free.pl RSS posts mentioning KTW/KRK
- `citybreak/run.py` - pipeline: windows -> fares -> trips -> transfers -> pearls -> `site/trips.json`
- `site/index.html`, `site/style.css`, `site/app.js` - static UI (d3 globe from jsdelivr), reads `trips.json` and `guides/<IATA>.json`
- `site/guides/<IATA>.json` - per-airport city guide written once by agents: target city, airport-to-centre transfer, 2-day plan with prices, budget. Many prices are estimates (`source: null`); the transfer price feeds the door-to-door total.

## Rules of the domain
- Owner and fiancée work from home Mon-Fri 08:00-16:00 and cannot take leave. Leave home after 16:00 on the last workday, be back home by 23:59 on the last free day (Sunday night, not Monday morning). Public holidays (incl. Wigilia) count as free days; no Thursday departures unless Friday is free.
- Default 2 people (`search.adults`); Ryanair prices are scanned for 2 and scaled in the UI for other counts.
- Direct flights only.
- "Pearl" = door-to-door total under `pearl.max_total_pln`, at least `min_hours_on_site` on site, and flights at most `max_vs_median` of the usual flight price for that destination (median of flight prices over the scan). A destination with fewer than 3 trips cannot be a pearl ("brak porównania"): a pearl must prove it is cheaper than usual. The price cap is re-checked in the UI for the chosen number of people.
- `hours_on_site` = landing to return departure, minus the transfer both ways and the destination airport buffers (`airport_buffer`). `leave_centre` is when to leave the city for the return flight; the UI warns when it is before 05:30. The UI shows "zwykle X zł, teraz Y zł" for each pearl.
- Last minute = flights leaving in the next 14 days (pearl or not) + Itaka packages that fit a free window (charters fly mid-week, so mostly holiday long weekends) + deal RSS posts.
- Hotels: there is no free legitimate API. Do not scrape Booking and do not invent hotel prices; the site links to Booking with dates and filters.

## Conventions
- New cost or time assumptions go into `config.toml` with a source and date, never as constants in code.
- Keep the request volume to unofficial APIs low (1 s pause between calls). The scan is ~50 requests.
- Design direction (after an `unslop` pass): night departure board. Ink neutral ramp in `style.css`, Archivo (narrow width for city names), weights 400-600, 4px spacing grid. Gold and the red/blue airmail stripe mark pearls only; nothing else gets the accent. Line icons inline (lucide shapes), no emoji.

## Gotchas
- Ryanair and Google Flights APIs are unofficial: no key, no SLA, can change or block any time.
- `roundTripFares` returns only the cheapest round trip per destination for the given filters, so the scan queries the Friday evening (with a departure-time filter) separately from the free days.
- Ryanair times are local at each airport. Home-side checks use KTW/KRK local time, which is Polish time.
- Wizz Air's own API answers 403. Google Flights (`fast-flights==3.1.0`, needs `typing_extensions` installed explicitly) works with the EU consent cookie `SOCS`; an empty result raises an exception instead of returning [] (unverified on GitHub Actions IPs).
- A4 Katowice-Krakow toll (72 zl return) ends after 15.03.2027 - handled by `toll_free_from`.
- The repo may become public (GitHub Pages): never commit the home address or anything more precise than travel times.
- Headless Edge cannot make windows narrower than ~500 px; check mobile layout through a 390 px iframe. Headless rAF is throttled, so the globe intro can be caught mid-rotation in screenshots.
- `hours_on_site` ignores DST changes (accepted).
- Booking.com: ToS forbids scraping, the Demand API needs an affiliate contract; Genius discounts only by manual booking through the link.
- Itaka: no API; `packages.py` reads the JSON in `<script id="__NEXT_DATA__">` of public result pages (robots.txt blocks only /api, /booking). Offer links use `?id%5B0%5D=<rateId>`. Prices are for 2 adults in a double room. If Itaka fails, the scan keeps the previous still-future packages.
- Not integrated, decided against or pending: Wizz/easyJet/LOT need Google Flights automation (ToS risk, user's call); RegioJet trains (public API) and FlixBus help only on long weekends; Travelplanet ToS forbids bots; TUI/Merlinx need contracts.
- The Actions scan may be blocked by Ryanair from GitHub IPs; the workflow keeps the previous `trips.json` if a scan returns fewer than 50 trips.

## Roadmap
1. Done: Ryanair, KTW+KRK, windows, door-to-door cost, pearls, globe UI, city guides, last minute, daily Actions run + Pages.
2. Wizz Air via Google Flights, price history (CSV like Smart-Home), push notifications (Smart-Home `wyslij.py` pattern).
3. Trains (RegioJet API has Katowice -> Praha/Wien/Budapest), hotel prices (Xotelo, free, TripAdvisor-based).
