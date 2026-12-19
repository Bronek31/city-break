"use strict";
/* City Break - UI. Data: trips.json (scan), guides/<IATA>.json (city plans). */

const $ = id => document.getElementById(id);
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const MONTHS = ["stycznia","lutego","marca","kwietnia","maja","czerwca","lipca","sierpnia","września","października","listopada","grudnia"];
const MON_SHORT = ["sty","lut","mar","kwi","maj","cze","lip","sie","wrz","paź","lis","gru"];
const fmtDay = new Intl.DateTimeFormat("pl-PL", { weekday: "short", day: "numeric", month: "short" });
const fmtTime = new Intl.DateTimeFormat("pl-PL", { hour: "2-digit", minute: "2-digit" });
const PL = new Intl.PluralRules("pl-PL");
const plural = (n, one, few, many) => `${n} ${({ one, few })[PL.select(n)] ?? many}`;
const zl = v => Math.round(v).toLocaleString("pl-PL");
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const when = s => { const d = new Date(s); return `${fmtDay.format(d)} ${fmtTime.format(d)}`; };
const hm = s => fmtTime.format(new Date(s));
const dayRange = (a, b) => {
  const A = new Date(a), B = new Date(b);
  if (a === b) return `${A.getDate()} ${MONTHS[A.getMonth()]}`;
  if (A.getMonth() === B.getMonth()) return `${A.getDate()}–${B.getDate()} ${MONTHS[A.getMonth()]}`;
  return `${A.getDate()} ${MONTHS[A.getMonth()]} – ${B.getDate()} ${MONTHS[B.getMonth()]}`;
};
const MODE = { car: "autem", public: "komunikacją", bus: "autobusem", train: "pociągiem" };
const HOLIDAY_SHORT = { "Wigilia Bożego Narodzenia": "Wigilia", "Boże Narodzenie (pierwszy dzień)": "Święta",
  "Boże Narodzenie (drugi dzień)": "Święta", "Nowy Rok": "Nowy Rok", "Święto Trzech Króli": "Trzech Króli" };
const ORIGIN_NAME = { KTW: "Katowice-Pyrzowice", KRK: "Kraków-Balice" };
const lower1 = x => x ? x.charAt(0).toLowerCase() + x.slice(1) : x;
const ICON = {
  x: `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>`,
  ext: `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>`,
  next: `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>`,
};
/* Pearl: flight-price and time rules come from the scan; the price cap is re-checked for the chosen number of people */
function isPearl(t) {
  const max = DATA?.pearl_rules?.max_total_pln ?? Infinity;
  const other = (t.not_pearl_because || []).filter(r => r !== "za drogo");
  return !other.length && cost(t).pp <= max;
}
/* Pearl proof: the flight price now against the usual (median) price of this route in the scan */
function vsHtml(t) {
  if (!isPearl(t) || !t.median_flights || (t.median_n ?? 3) < 3 || t.vs_median >= 0.97) return "";
  const pct = Math.round((1 - t.vs_median) * 100);
  return `<div class="vs">
    <span>Loty zwykle <b>${zl(t.median_flights)} zł</b>, teraz <span class="now">${zl(t.price_flights)} zł</span> za osobę, ${pct}% taniej</span>
    <span class="vs-bar" aria-hidden="true"><i style="width:${Math.round(t.vs_median * 100)}%"></i></span>
  </div>`;
}

const state = { people: 2, airport: "ALL", pearlsOnly: true, max: 700, week: null, city: null };
const open = new Set();
let DATA = null;
const guides = new Map();

/* ---------- costs for N people ---------- */
function cost(t, n = state.people) {
  const acc = t.access.reduce((best, a) => {
    const c = a.fixed + n * a.per_person;
    return !best || c < best.c ? { a, c } : best;
  }, null);
  const flights = n * t.price_flights;
  const transfer = n * (t.transfer?.pp || 0);
  const total = flights + acc.c + transfer;
  return { flights, access: acc.c, accessMode: acc.a, transfer, total, pp: total / n };
}
const destName = t => t.transfer?.target_city || t.city;

/* ---------- filtering ---------- */
function baseTrips() {
  const now = Date.now();
  return DATA.trips.filter(t => (state.airport === "ALL" || t.origin === state.airport)
    && new Date(cost(t).accessMode.leave_home) > now);
}
function visibleTrips() {
  return baseTrips()
    .filter(t => (!state.pearlsOnly || isPearl(t)) && cost(t).pp <= state.max)
    .filter(t => !state.week || t.window.from === state.week)
    .filter(t => !state.city || t.dest === state.city)
    .sort((a, b) => cost(a).pp - cost(b).pp);
}

/* ---------- tickets ---------- */
function ticket(t, big = false) {
  const c = cost(t);
  const tag = big ? "h2" : "h3";
  return `
  <button class="ticket${isPearl(t) ? " is-pearl" : ""}" data-id="${esc(t.id)}" aria-label="${esc(destName(t))}, szczegóły wyjazdu">
    <div class="main">
      ${isPearl(t) ? `<span class="pearl-mark">Perełka</span>` : ""}
      <${tag} class="city">${esc(destName(t))}</${tag}>
      <div class="country">${esc(t.country)}${t.transfer?.target_city && t.transfer.target_city !== t.city ? `, lotnisko ${esc(t.city)}` : ""}, ${airlineMark(t)} ${esc(carrierOf(t))} z ${t.origin === "KTW" ? "Katowic" : "Krakowa"}</div>
      <div class="legs">
        <div class="leg"><b>tam</b><span>${when(t.out_dep)}, lądowanie ${hm(t.out_arr)}</span></div>
        <div class="leg"><b>powrót</b><span>${when(t.in_dep)}, w domu ${t.in_dep.slice(0, 10) === c.accessMode.back_home.slice(0, 10) ? hm(c.accessMode.back_home) : when(c.accessMode.back_home)}</span></div>
      </div>
      <div class="facts">
        <span>${Math.round(t.hours_on_site)} h w mieście</span>
        ${t.stops ? `<span>z przesiadką</span>` : ""}
        <span>${t.nights ? plural(t.nights, "noc", "noce", "nocy") : "bez noclegu"}</span>
        <span>${MODE[c.accessMode.mode]} na lotnisko</span>
      </div>
      ${vsHtml(t)}
    </div>
    <div class="stub">
      <div>
        <div class="total">${zl(c.total)} <small>zł za ${plural(state.people, "osobę", "osoby", "osób")}</small></div>
        <div class="per">${zl(c.pp)} zł za osobę, bez hotelu${t.price_source === "cache" ? ", cena z ostatnich dni" : ""}</div>
      </div>
      <span class="open-hint">Plan i koszty ${ICON.next}</span>
    </div>
  </button>`;
}

function renderHero(trips) {
  const best = trips[0];
  const head = `<h1>Tanie weekendy z Katowic i Krakowa, liczone od drzwi do drzwi</h1>`;
  $("hero").innerHTML = best
    ? `${head}<p class="lead">Najtańszy teraz: <b>${esc(destName(best))}, ${dayRange(best.window.from, best.window.to)}</b>. Wylot po pracy w piątek albo w weekend, w domu najpóźniej w niedzielę w nocy.</p>${ticket(best, true)}`
    : `${head}<p class="lead">${state.week || state.city
        ? `Brak wyjazdów w wybranym terminie albo mieście. <button id="clearF" class="more">Pokaż wszystkie</button>`
        : "Nic nie pasuje do filtrów. Podnieś limit ceny albo wyłącz „Tylko perełki”."}</p>`;
}

function renderWeeks() {
  const all = baseTrips().filter(t => cost(t).pp <= state.max);
  const trips = all.filter(t => !state.pearlsOnly || isPearl(t));
  $("weeksTitle").textContent = state.pearlsOnly ? "Najtańsza perełka w każdy weekend, za osobę" : "Najtańszy wyjazd w każdy weekend, za osobę";
  const mins = DATA.windows.map(w => {
    const ts = trips.filter(t => t.window.from === w.from).sort((a, b) => cost(a).pp - cost(b).pp);
    return { w, best: ts[0] || null, n: ts.length, any: all.filter(t => t.window.from === w.from).length };
  }).filter(m => new Date(m.w.to + "T23:59") > new Date());
  const prices = mins.filter(m => m.best).map(m => cost(m.best).pp);
  const hi = Math.max(...prices, 1), lo = Math.min(...prices, hi);
  $("weeks").innerHTML = mins.map(({ w, best, n, any }) => {
    const A = new Date(w.from), B = new Date(w.to);
    const label = w.from === w.to ? `${A.getDate()} ${MON_SHORT[A.getMonth()]}` :
      A.getMonth() === B.getMonth() ? `${A.getDate()}–${B.getDate()} ${MON_SHORT[A.getMonth()]}` :
      `${A.getDate()} ${MON_SHORT[A.getMonth()]}–${B.getDate()} ${MON_SHORT[B.getMonth()]}`;
    const min = best ? cost(best).pp : null;
    const h = min == null ? 0 : Math.max(6, 100 * min / hi);
    const cls = min != null && min <= lo * 1.08 ? (isPearl(best) ? " cheap is-pearl" : " cheap") : "";
    const count = n ? plural(n, "wyjazd", "wyjazdy", "wyjazdów") : any ? "bez perełek" : "brak lotów";
    return `<button class="week${cls}" data-week="${w.from}" aria-pressed="${state.week === w.from}"${n ? "" : " disabled"}>
      <span class="bar-box">${min == null ? "" : `<span class="wbar" style="height:${h}%"></span>`}</span>
      <span class="p${min == null ? " none" : ""}">${min == null ? "–" : `${zl(min)} zł`}</span>
      <span class="d"><b>${label}</b>${w.long ? "długi weekend, " : ""}${count}</span>
    </button>`;
  }).join("");
}

/* Last minute: flights leaving in the next 14 days, agency packages that fit a free window, deal posts */
const LAST_MINUTE_DAYS = 14;
function packageCard(p) {
  const n = state.people;
  const ref = p.lowest_30d_pp || p.catalog_pp;         // Omnibus lowest 30-day price beats the catalogue price
  const off = ref > p.price_pp * 1.01 ? Math.round((1 - p.price_pp / ref) * 100) : 0;
  const refLabel = p.lowest_30d_pp ? "najniższa z 30 dni" : "katalogowo";
  const dates = p.out_dep ? `${when(p.out_dep)} → ${when(p.in_arr)}` : `${p.out_date} → ${p.in_date}`;
  return `<a class="pkg" href="${esc(p.url)}" target="_blank" rel="noopener">
    <span class="pkg-src">${esc(p.supplier)}, lot z ${p.origin === "KTW" ? "Katowic" : "Krakowa"}</span>
    <span class="pkg-dest">${esc(p.dest)}</span>
    <span class="pkg-hotel">${esc(p.title)}${p.meal ? `, ${esc(p.meal.toLowerCase())}` : ""}</span>
    <span class="pkg-dates">${dates}, ${plural(p.nights, "noc", "noce", "nocy")}${p.hours_confirmed ? "" : ", godziny lotów do potwierdzenia"}</span>
    <span class="pkg-price"><b>${zl(p.price_pp * 2)} zł</b> za 2 osoby w pokoju 2-osobowym, lot + hotel${n !== 2 ? `, dla ${plural(n, "osoby", "osób", "osób")} cena w ofercie` : ""}${off ? `<span class="pkg-off">${refLabel} ${zl(ref * 2)} zł, teraz ${off}% taniej</span>` : ""}</span>
    <span class="open-hint">Zobacz ofertę ${ICON.ext}</span>
  </a>`;
}
function renderLastMinute() {
  const now = Date.now();
  const soon = baseTrips()
    .filter(t => (new Date(t.out_dep) - now) / 864e5 <= LAST_MINUTE_DAYS && new Date(t.out_dep) > now)
    .sort((a, b) => cost(a).pp - cost(b).pp);
  const seen = new Set(), pick = [];
  for (const t of soon) { if (!seen.has(t.dest)) { seen.add(t.dest); pick.push(t); } if (pick.length === 3) break; }
  const pkgs = (DATA.packages || []).filter(p => state.airport === "ALL" || p.origin === state.airport)
    .filter(p => !p.out_dep || new Date(p.out_dep) > now);
  const pSeen = new Set(), pPick = [];
  for (const p of pkgs) { const k = p.dest + p.out_date; if (!pSeen.has(k)) { pSeen.add(k); pPick.push(p); } if (pPick.length === 6) break; }
  // week-long trips need days off, which you cannot take: leave them out
  const deals = (DATA.deals || []).filter(d => !d.long).sort((a, b) => b.weekend - a.weekend);
  const box = $("lastMinute");
  box.hidden = false;
  box.innerHTML = `<h2>Last minute</h2>
    <div class="lm-block">
      <h3>Same loty, wylot w ciągu ${LAST_MINUTE_DAYS} dni <span class="tag">najtańsze, także te, które nie są perełkami</span></h3>
      ${pick.length ? `<div class="grid">${pick.map(t => ticket(t)).join("")}</div>`
        : `<p class="empty">W najbliższych ${LAST_MINUTE_DAYS} dniach nie ma lotów bezpośrednich, które mieszczą się w wolnym czasie.</p>`}
    </div>
    <div class="lm-block">
      <h3>Biura podróży: lot + hotel w wolne dni <span class="tag">krótkie pakiety last minute, które mieszczą się w weekendzie albo w długim weekendzie, ceny z oferty dla 2 osób</span></h3>
      ${pPick.length ? `<div class="pkgs">${pPick.map(packageCard).join("")}</div>`
        : `<p class="empty">Żaden krótki pakiet last minute nie mieści się teraz w wolnych dniach. Biura latają czarterami głównie w środku tygodnia, więc pasują zwykle tylko długie weekendy.</p>`}
    </div>
    ${deals.length ? `<div class="lm-block">
      <h3>Okazje z blogów z wylotem z Katowic lub Krakowa <span class="tag">lastminuter.pl i fly4free.pl, bez tygodniowych wyjazdów na urlop; sprawdź daty</span></h3>
      <ul class="deals">${deals.slice(0, 8).map(d => `<li><a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.title)}</a>
        <span class="deal-meta">${esc(d.source)}${d.weekend ? ", weekendowo" : ", termin do sprawdzenia"}</span></li>`).join("")}</ul>
    </div>` : ""}`;
}

function renderList(trips) {
  const rest = trips.slice(1);
  const byWin = new Map(DATA.windows.map(w => [w.from, { ...w, trips: [] }]));
  for (const t of rest) byWin.get(t.window.from)?.trips.push(t);
  const html = [...byWin.values()].filter(w => w.trips.length).map(w => {
    const shown = open.has(w.from) ? w.trips : w.trips.slice(0, 6);
    return `<section class="weekend">
      <h2>${dayRange(w.from, w.to)}${w.holidays.length ? `<span class="tag">${w.long ? "długi weekend: " : ""}${esc([...new Set(w.holidays.map(h => HOLIDAY_SHORT[h] || h))].join(", "))}</span>` : ""}</h2>
      <div class="grid">${shown.map(t => ticket(t)).join("")}</div>
      ${w.trips.length > shown.length ? `<button class="more" data-win="${w.from}">Pokaż wszystkie (${w.trips.length})</button>` : ""}
    </section>`;
  }).join("");
  $("list").innerHTML = html || (trips.length ? "" : `<p class="empty">Nic nie pasuje do filtrów.</p>`);
  const hidden = state.pearlsOnly ? baseTrips().filter(t => !isPearl(t) && t.price_source !== "ryanair" && cost(t).pp <= state.max
    && (!state.week || t.window.from === state.week) && (!state.city || t.dest === state.city)).length : 0;
  $("count").textContent = plural(trips.length, "wyjazd", "wyjazdy", "wyjazdów")
    + (hidden ? `, a ${hidden} lotów innych linii (Wizz Air i in.) po odznaczeniu „Tylko perełki”` : "");

  const f = [];
  if (state.week) { const w = DATA.windows.find(x => x.from === state.week); f.push(dayRange(w.from, w.to)); }
  if (state.city) f.push(destName(DATA.trips.find(t => t.dest === state.city)));
  $("activeFilter").hidden = !f.length;
  $("activeFilter").innerHTML = f.length ? `Tylko: ${esc(f.join(", "))} <button id="clearF" aria-label="Pokaż wszystko">${ICON.x}</button>` : "";
}

function render() {
  const trips = visibleTrips();
  renderHero(trips);
  renderWeeks();
  renderLastMinute();
  renderList(trips);
  $("pCount").textContent = plural(state.people, "osoba", "osoby", "osób");
  const pr = DATA.pearl_rules;
  if (pr) $("pearlRule").innerHTML = `<span><b>Perełka</b> to wyjazd, w którym loty kosztują najwyżej ${Math.round(pr.max_vs_median * 100)}% zwykłej ceny tej trasy (mediana wszystkich terminów w skanie), całość bez hotelu to najwyżej ${pr.max_total_pln} zł za osobę i na miejscu macie co najmniej ${pr.min_hours_on_site} h. Zwykle jest drożej, dlatego przy każdej perełce widać obie ceny.</span>`;
  Globe.setTrips(trips);
}

/* ---------- detail ---------- */
async function loadGuide(iata) {
  if (guides.has(iata)) return guides.get(iata);
  const p = fetch(`guides/${iata}.json`).then(r => r.ok ? r.json() : null).catch(() => null);
  guides.set(iata, p);
  return p;
}
const pln = (v, cur) => { const r = DATA.rates?.pln?.[cur]; return r == null || v == null ? null : v * r; };
const money = (v, cur) => {
  if (v == null) return "";
  if (v === 0) return "za darmo";
  const p = pln(v, cur);
  const local = `${v.toLocaleString("pl-PL", { maximumFractionDigits: 2 })} ${cur}`;
  return cur === "PLN" ? `${zl(v)} zł` : p == null ? local : `${zl(p)} zł <span class="small">(${local})</span>`;
};

function ryanairLink(t) {
  const q = new URLSearchParams({ adults: state.people, teens: 0, children: 0, infants: 0,
    dateOut: t.out_dep.slice(0, 10), dateIn: t.in_dep.slice(0, 10), isReturn: "true",
    originIata: t.origin, destinationIata: t.dest });
  return `https://www.ryanair.com/pl/pl/trip/flights/select?${q}`;
}
function flightsLink(t) {
  if ((t.carrier || "Ryanair") === "Ryanair") return ryanairLink(t);
  const q = `Flights from ${t.origin} to ${t.dest} on ${t.out_dep.slice(0, 10)} through ${t.in_dep.slice(0, 10)}${t.stops ? "" : " nonstop"} ${state.people} adults`;
  return `https://www.google.com/travel/flights?hl=pl&curr=PLN&q=${encodeURIComponent(q)}`;
}
const carrierOf = t => t.carrier || "Ryanair";
/* Airline mark: IATA code in the airline's colours (not its logo) */
const AIRLINE_COLORS = { FR: ["#073590", "#f1c933"], RK: ["#073590", "#f1c933"], W6: ["#c6007e", "#fff"], W4: ["#c6007e", "#fff"],
  LO: ["#0b3d91", "#fff"], D8: ["#d81939", "#fff"], DY: ["#d81939", "#fff"], KL: ["#00a1de", "#fff"], LH: ["#05164d", "#f9b000"],
  U2: ["#ff6600", "#fff"], EW: ["#a9005f", "#fff"], G9: ["#e4002b", "#fff"], FZ: ["#00377a", "#f37321"], TK: ["#c70a0c", "#fff"] };
const airlineCode = t => ((t.flights?.[0] || "").match(/^[A-Z0-9]{2}/) || ["FR"])[0];
function airlineMark(t) {
  const code = airlineCode(t), [bg, fg] = AIRLINE_COLORS[code] || ["#2a2f3b", "#eef0f5"];
  return `<span class="al" style="--al-bg:${bg};--al-fg:${fg}" title="${esc(carrierOf(t))}">${code}</span>`;
}
function priceNote(t) {
  if (t.price_source === "cache") return "cena z wyszukiwań z ostatnich dni, jeszcze niesprawdzona";
  if (t.price_source === "live") return `cena sprawdzona ${t.price_checked === new Date().toISOString().slice(0, 10) ? "dziś" : new Date(t.price_checked).toLocaleDateString("pl-PL", { day: "numeric", month: "long" })} w Google Flights`;
  return "";
}
function bookingLink(t, g) {
  const q = new URLSearchParams({ ss: g?.target_city || t.city, checkin: t.check_in, checkout: t.check_out,
    group_adults: state.people, no_rooms: 1, order: "price", nflt: "review_score=80" });
  return `https://www.booking.com/searchresults.pl.html?${q}`;
}

async function openDetail(id) {
  const t = DATA.trips.find(x => x.id === id);
  if (!t) return;
  const dlg = $("detail");
  dlg.innerHTML = detailHtml(t, null, true);
  if (!dlg.open) dlg.showModal();
  const g = await loadGuide(t.dest);
  dlg.innerHTML = detailHtml(t, g, false);
  loadWeather(t);
  loadHistory().then(h => { const box = $("hist"); if (box) box.innerHTML = historyHtml(t, h); });
}

/* ---------- price history (site/history.json, one row per destination and day) ---------- */
let HISTORY = null;
function loadHistory() {
  HISTORY ??= fetch("history.json", { cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null);
  return HISTORY;
}
const shortDay = s => { const d = new Date(s); return `${d.getDate()} ${MON_SHORT[d.getMonth()]}`; };

function historyHtml(t, h) {
  const rows = h?.dest?.[t.dest];
  if (!rows?.length) return "";
  const city = esc(destName(t));
  const low = rows.reduce((a, r) => r[1] < a[1] ? r : a);
  const last = rows[rows.length - 1];
  const head = `<h3>Historia ceny <span class="tag">najtańszy lot do ${city} w obie strony za osobę, w dowolny wolny termin z KTW lub KRK, dzień po dniu</span></h3>`;
  const summary = `<p class="hist-sum">Najtaniej od ${shortDay(h.since)}: <b>${zl(low[1])} zł</b> (${shortDay(low[0])}, wylot ${shortDay(low[4])}). ${last[0] === new Date().toLocaleDateString("sv-SE") ? "Dziś" : `Ostatnio (${shortDay(last[0])})`} najtaniej ${zl(last[1])} zł, typowo ${zl(last[2])} zł. Ten wyjazd: ${zl(t.price_flights)} zł.</p>`;
  if (rows.length < 3) return `${head}${summary}<p class="small">Ceny zapisuję codziennie od ${shortDay(h.since)}. Wykres pojawi się po kilku dniach.</p>`;
  // drawn at about the real width, so the 11px labels stay 11px on a phone
  const W = Math.max(320, Math.min(640, ($("hist")?.nextElementSibling?.clientWidth || 640))), H = 168, L = 40, R = 72, T = 12, B = 24;
  const t0 = Date.parse(rows[0][0]), t1 = Math.max(Date.parse(last[0]), t0 + 864e5);
  const vals = rows.flatMap(r => [r[1], r[2]]).concat(t.price_flights);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = Math.max(10, (hi - lo) * .1); lo = Math.max(0, lo - pad); hi += pad;
  const x = d => L + (Date.parse(d) - t0) / (t1 - t0) * (W - L - R);
  const y = v => T + (hi - v) / (hi - lo) * (H - T - B);
  const line = i => rows.map((r, k) => `${k ? "L" : "M"}${x(r[0]).toFixed(1)},${y(r[i]).toFixed(1)}`).join("");
  const ticks = [lo, (lo + hi) / 2, hi].map(v => Math.round(v / 10) * 10);
  const xt = [rows[0], rows[Math.floor(rows.length / 2)], last].filter((r, i, a) => a.indexOf(r) === i);
  const gold = isPearl(t);
  // end labels, pushed apart so close values stay readable
  const labs = [[y(t.price_flights), "ten wyjazd", "lab"], [y(last[2]), "typowo", "lab"], [y(last[1]), "najtaniej", "lab lab-low"]]
    .sort((a, b) => a[0] - b[0]);
  labs.forEach((l, i) => { if (i && l[0] - labs[i - 1][0] < 14) l[0] = labs[i - 1][0] + 14; });
  return `${head}${summary}
  <svg class="hist" viewBox="0 0 ${W} ${H}" role="img" aria-label="Najtańsza cena lotu do ${city} dzień po dniu od ${shortDay(rows[0][0])}">
    ${ticks.map(v => `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${zl(v)}</text>`).join("")}
    ${xt.map(r => `<text class="ax" x="${x(r[0])}" y="${H - 6}" text-anchor="middle">${shortDay(r[0])}</text>`).join("")}
    <line class="ref" x1="${L}" x2="${W - R}" y1="${y(t.price_flights)}" y2="${y(t.price_flights)}"/>
    <path class="med" d="${line(2)}"/><path class="low" d="${line(1)}"/>
    ${labs.map(([ly, txt, cls]) => `<text class="${cls}" x="${W - R + 6}" y="${ly + 4}">${txt}</text>`).join("")}
    ${rows.map(r => `<g class="pt"><circle class="hit" cx="${x(r[0])}" cy="${y(r[1])}" r="12"/><circle class="dot${gold && r === last ? " gold" : ""}" cx="${x(r[0])}" cy="${y(r[1])}" r="4"/><title>${shortDay(r[0])}: najtaniej ${zl(r[1])} zł (wylot ${shortDay(r[4])}), typowo ${zl(r[2])} zł, ${r[3]} terminów</title></g>`).join("")}
  </svg>
  <details class="hist-table"><summary>Tabela</summary><table class="costs">
    <tr><td>Dzień</td><td>Najtaniej</td><td>Typowo</td></tr>
    ${rows.slice().reverse().map(r => `<tr><td>${shortDay(r[0])}<span class="sub">wylot ${shortDay(r[4])}, ${r[3]} terminów</span></td><td>${zl(r[1])} zł</td><td>${zl(r[2])} zł</td></tr>`).join("")}
  </table></details>`;
}

function detailHtml(t, g, loading) {
  const c = cost(t), n = state.people;
  const a = c.accessMode;
  const cur = g?.currency;
  const b = g?.budget_per_person;
  const onSite = b ? n * ((pln(b.entries, cur) || 0) + (pln(b.transit, cur) || 0) + (pln(b.food, cur) || 0)) : null;
  const tr = t.transfer;
  const timeline = [
    [a.leave_home, `Wyjście z domu, ${(a.mode === "bus" || a.mode === "train") ? esc(a.detail.split(", powrót")[0]) : MODE[a.mode]} na lotnisko ${ORIGIN_NAME[t.origin] || t.origin}`],
    [t.out_dep, `Wylot ${t.flights[0] || ""}, ${t.origin} → ${t.dest} (${esc(t.city)})${t.stops ? ", z przesiadką: sprawdźcie lotnisko i czas na przesiadkę przed zakupem" : ""}`],
    [t.out_arr, `Lądowanie${tr ? `, dalej ${esc(lower1(tr.how))}, ok. ${tr.minutes} min` : ""}`],
    [t.in_dep, `Wylot powrotny${t.stops ? " z przesiadką" : ""}${t.flights[1] ? ` ${t.flights[1]}` : ""}${tr && t.leave_centre ? `, z centrum wyjdźcie ok. ${hm(t.leave_centre)}${t.leave_centre.slice(11, 16) < "05:30" ? " (komunikacja może jeszcze nie kursować, policzcie taksówkę)" : ""}` : ""}`],
    [t.in_arr, `Lądowanie w ${t.origin === "KTW" ? "Katowicach" : "Krakowie"}`],
    [a.back_home, "W domu"],
  ];
  return `
  <div class="d-head${isPearl(t) ? " is-pearl" : ""}">
    <button class="d-close" data-close aria-label="Zamknij">${ICON.x}</button>
    ${isPearl(t) ? `<span class="pearl-mark">Perełka</span>` : ""}
    <h2 class="city" id="dTitle">${esc(destName(t))}</h2>
    <div class="country">${esc(t.country)}, ${dayRange(t.out_dep.slice(0, 10), t.in_dep.slice(0, 10))}, ${plural(n, "osoba", "osoby", "osób")}</div>
    ${vsHtml(t)}
    ${g?.intro ? `<p class="d-intro">${esc(g.intro)}</p>` : ""}
  </div>
  <div class="d-body${isPearl(t) ? " is-pearl" : ""}">
    <section>
      <h3>Ile to kosztuje</h3>
      <table class="costs">
        <tr><td>${airlineMark(t)} Loty w obie strony<span class="sub">${esc([...t.flights.filter(Boolean), carrierOf(t)].join(", "))}, tylko bagaż podręczny pod siedzenie${priceNote(t) ? `; ${priceNote(t)}` : ""}</span></td><td>${zl(c.flights)} zł</td></tr>
        <tr><td>Dojazd z domu na lotnisko i z powrotem<span class="sub">${a.mode === "car" ? "autem: " : ""}${esc(a.detail)}</span></td><td>${zl(c.access)} zł</td></tr>
        ${tr ? `<tr><td>Lotnisko ↔ centrum, w obie strony<span class="sub">${esc(tr.how)}, ${tr.minutes} min</span></td><td>${zl(c.transfer)} zł</td></tr>` : ""}
        <tr class="sum"><td>Razem bez hotelu</td><td>${zl(c.total)} zł</td></tr>
        ${onSite != null ? `<tr class="extra"><td>Na miejscu, orientacyjnie<span class="sub">bilety wstępu, komunikacja i jedzenie według planu poniżej</span></td><td>+ ${zl(onSite)} zł</td></tr>` : ""}
        ${t.nights ? `<tr class="extra"><td>Hotel, ${plural(t.nights, "noc", "noce", "nocy")}<span class="sub">sprawdź na Bookingu; zalogowany z Genius płacisz 10–20% mniej w części hoteli</span></td><td>+ hotel</td></tr>` : ""}
      </table>
    </section>
    <section id="hist"></section>
    <section>
      <h3>Plan podróży</h3>
      <ol class="timeline">${timeline.map(([d, s]) => `<li><time>${when(d)}</time><span>${s}</span></li>`).join("")}</ol>
    </section>
    <section id="wx"></section>
    ${loading ? `<p class="small">Wczytuję plan zwiedzania…</p>` : g ? guideHtml(g) : `<p class="small">Plan zwiedzania dla tego miasta jest w przygotowaniu.</p>`}
    <section class="actions">
      <a class="btn primary" href="${esc(flightsLink(t))}" target="_blank" rel="noopener">${carrierOf(t) === "Ryanair" ? "Sprawdź loty na Ryanair" : "Sprawdź loty w Google Flights"}</a>
      ${t.nights ? `<a class="btn" href="${esc(bookingLink(t, g))}" target="_blank" rel="noopener">Hotele na Bookingu</a>` : ""}
    </section>
  </div>`;
}

function guideHtml(g) {
  const cur = g.currency;
  const costs = Object.values(g.costs || {}).filter(x => x && x.price != null);
  return `
    <section>
      <h3>Co zobaczyć</h3>
      ${g.season_note ? `<p class="small">${esc(g.season_note)}</p>` : ""}
      <div class="days">${(g.days || []).map(d => `
        <div class="day"><h4>${esc(d.title)}</h4>
          ${(d.stops || []).map(s => `<div class="stop"><span>${esc(s.name)}</span><span class="pr">${money(s.price, cur)}</span>
            <span class="what">${esc(s.what)}${s.booking_tip ? ` ${esc(s.booking_tip)}` : ""}</span></div>`).join("")}
        </div>`).join("")}
      </div>
    </section>
    <section class="lists">
      ${costs.length ? `<div><h3>Ceny na miejscu</h3><ul>${costs.map(x => `<li>${esc(x.label)}: ${money(x.price, cur)}</li>`).join("")}</ul></div>` : ""}
      ${g.food?.length ? `<div><h3>Jedzenie</h3><ul>${g.food.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
      ${g.free?.length ? `<div><h3>Za darmo</h3><ul>${g.free.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
      ${g.tips?.length ? `<div><h3>Warto wiedzieć</h3><ul>${g.tips.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    </section>
    <p class="small">Ceny w planie sprawdzone ${esc(g.checked || "")}; część to szacunki. Kursy walut NBP z ${esc(DATA.rates?.date || "")}.</p>`;
}

const WMO = c => c === 0 ? "słońce" : c <= 3 ? "częściowe zachmurzenie" : c <= 48 ? "mgła" : c <= 67 ? "deszcz" : c <= 77 ? "śnieg" : c <= 82 ? "przelotny deszcz" : c <= 86 ? "śnieg" : "burze";
async function loadWeather(t) {
  const ap = DATA.airports?.[t.dest];
  const days = (new Date(t.out_dep) - new Date()) / 864e5;
  const box = document.querySelector("#detail #wx");
  if (!ap || !box || days > 14) return;
  try {
    const q = new URLSearchParams({ latitude: ap.lat, longitude: ap.lon, timezone: "auto",
      daily: "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
      start_date: t.out_dep.slice(0, 10), end_date: t.in_dep.slice(0, 10) });
    const r = await fetch(`https://api.open-meteo.com/v1/forecast?${q}`);
    const w = await r.json();
    if (!w.daily) return;
    box.innerHTML = `<h3>Pogoda</h3><div class="weather">${w.daily.time.map((d, i) => `
      <div class="wday">${fmtDay.format(new Date(d)).replace(/,.*/, "")} ${new Date(d).getDate()}
      <b>${Math.round(w.daily.temperature_2m_max[i])}° / ${Math.round(w.daily.temperature_2m_min[i])}°</b>
      ${WMO(w.daily.weather_code[i])}, deszcz ${w.daily.precipitation_probability_max[i] ?? "?"}%</div>`).join("")}</div>`;
  } catch { /* forecast is optional */ }
}

/* ---------- globe ---------- */
const Globe = (() => {
  const canvas = $("globe");
  const ctx = canvas.getContext("2d");
  let land = null, borders = null, size = 0, dpr = 1;
  let rot = [-24, -44, 0];                 // intro starts east, swings to Europe
  const home = [-8, -47, 0];              // centred on Europe: all cheap routes live here
  let zoom = 2.6;                          // >1 = closer; the globe's edge curves past the canvas
  let arcs = [], dots = [], hover = null, t0 = performance.now(), introAt = null, dragging = false;
  const projection = d3.geoOrthographic().clipAngle(90).precision(.4);
  const path = d3.geoPath(projection, ctx);
  const graticule = d3.geoGraticule10();

  function resize() {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    size = r.width;
    canvas.width = r.width * dpr; canvas.height = r.height * dpr;
    projection.translate([r.width / 2, r.height / 2]).scale(r.width * 0.47 * zoom);
  }

  function setTrips(trips) {
    if (!DATA) return;
    const seen = new Map();
    for (const t of trips) if (!seen.has(t.dest) && DATA.airports?.[t.dest]?.lat != null) seen.set(t.dest, t);
    const pick = [...seen.values()].slice(0, 14);
    arcs = pick.map((t, i) => {
      const a = DATA.origins[t.origin], b = DATA.airports[t.dest];
      return { t, from: [a.lon, a.lat], to: [b.lon, b.lat], interp: d3.geoInterpolate([a.lon, a.lat], [b.lon, b.lat]), phase: i * 0.137, born: performance.now() + i * 90 };
    });
    dots = pick.map((t, i) => ({ t, at: [DATA.airports[t.dest].lon, DATA.airports[t.dest].lat], rank: i }));
    if (REDUCED) draw(performance.now());
  }

  function visible(p) { return d3.geoDistance(p, [-rot[0], -rot[1]]) < Math.PI / 2 - 0.02; }

  function draw(now) {
    const w = size, h = size;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    projection.rotate(rot);
    const [cx, cy] = projection.translate(), r = projection.scale();

    // sea: one ink tone, a small shift toward the lit side
    const sea = ctx.createRadialGradient(cx - r * .3, cy - r * .35, r * .1, cx, cy, r);
    sea.addColorStop(0, "#10131b"); sea.addColorStop(1, "#0b0d14");
    ctx.fillStyle = sea; ctx.beginPath(); path({ type: "Sphere" }); ctx.fill();
    ctx.strokeStyle = "rgba(238,240,245,.04)"; ctx.lineWidth = .6; ctx.beginPath(); path(graticule); ctx.stroke();
    if (land) {
      ctx.fillStyle = "#1d2230"; ctx.beginPath(); path(land); ctx.fill();
      ctx.strokeStyle = "rgba(238,240,245,.10)"; ctx.lineWidth = .6; ctx.beginPath(); path(borders); ctx.stroke();
    }
    ctx.strokeStyle = "rgba(238,240,245,.10)"; ctx.lineWidth = 1; ctx.beginPath(); path({ type: "Sphere" }); ctx.stroke();

    // arcs: airmail dashes
    for (const arc of arcs) {
      const grow = REDUCED ? 1 : Math.min(1, Math.max(0, (now - arc.born) / 900));
      if (grow <= 0) continue;
      const pts = d3.range(0, grow + 1e-9, 0.02).map(arc.interp);
      const line = { type: "LineString", coordinates: pts };
      const hot = hover === arc.t.dest;
      ctx.lineWidth = hot ? 2 : 1.2;
      ctx.strokeStyle = hot ? "#f2c14e" : isPearl(arc.t) ? "rgba(242,193,78,.55)" : "rgba(163,169,184,.4)";
      ctx.beginPath(); path(line); ctx.stroke();
      // plane
      if (grow >= 1) {
        const k = REDUCED ? 0.55 : ((now / 1000) * 0.07 + arc.phase) % 1;
        const p = arc.interp(k), p2 = arc.interp(Math.min(1, k + 0.01));
        if (visible(p)) {
          const [x, y] = projection(p), [x2, y2] = projection(p2);
          plane(x, y, Math.atan2(y2 - y, x2 - x));
        }
      }
    }
    // origins
    for (const o of Object.values(DATA?.origins || {})) {
      const p = [o.lon, o.lat];
      if (!visible(p)) continue;
      const [x, y] = projection(p);
      ctx.fillStyle = "#eef0f5"; ctx.beginPath(); ctx.arc(x, y, 3.5, 0, 2 * Math.PI); ctx.fill();
    }
    // cities: gold dot = pearl; labels placed cheapest first, skipped when they would overlap
    ctx.font = `500 ${Math.max(12, Math.round(size / 52))}px Archivo, sans-serif`;
    ctx.textBaseline = "middle";
    const order = [...dots].filter(d => visible(d.at))
      .sort((a, b) => (b.t.dest === hover) - (a.t.dest === hover) || a.rank - b.rank);
    // every dot is an obstacle, so a label never hides another city
    const placed = order.map(d => { const [x, y] = projection(d.at); return { x: x - 5, y: y - 5, w: 10, h: 10, self: d }; });
    for (const o of placed) {
      const d = o.self, x = o.x + 5, y = o.y + 5;
      ctx.fillStyle = isPearl(d.t) ? "#f2c14e" : "#a3a9b8";
      ctx.beginPath(); ctx.arc(x, y, hover === d.t.dest ? 4.5 : 3.5, 0, 2 * Math.PI); ctx.fill();
      ctx.strokeStyle = "#0b0d14"; ctx.lineWidth = 1.5; ctx.stroke();
    }
    for (const d of order) {
      const [x, y] = projection(d.at);
      const name = destName(d.t), price = `${zl(cost(d.t).pp)} zł`;
      const wn = ctx.measureText(name + " ").width, wp = ctx.measureText(price).width;
      const box = { x: x + 8, y: y - 11, w: wn + wp + 12, h: 22 };
      if (box.x + box.w > size * .9) box.x = x - 8 - box.w;
      if (placed.some(o => o.self !== d && box.x < o.x + o.w + 4 && o.x < box.x + box.w + 4 && box.y < o.y + o.h + 2 && o.y < box.y + box.h + 2)) continue;
      placed.push(box);
      ctx.fillStyle = "rgba(11,13,20,.86)";
      ctx.beginPath(); ctx.roundRect(box.x, box.y, box.w, box.h, 4); ctx.fill();
      ctx.fillStyle = "#eef0f5"; ctx.fillText(name, box.x + 6, y + 1);
      ctx.fillStyle = isPearl(d.t) ? "#f2c14e" : "#a3a9b8"; ctx.fillText(price, box.x + 6 + wn, y + 1);
    }
  }

  function plane(x, y, ang) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
    ctx.fillStyle = "#eef0f5";
    ctx.scale(.8, .8);
    ctx.beginPath();
    ctx.moveTo(8, 0); ctx.lineTo(-6, -2); ctx.lineTo(-9, -7); ctx.lineTo(-11, -7); ctx.lineTo(-9, -1.5);
    ctx.lineTo(-11, -1.2); ctx.lineTo(-12.5, -3.5); ctx.lineTo(-13.5, -3.5); ctx.lineTo(-12.5, 0);
    ctx.lineTo(-13.5, 3.5); ctx.lineTo(-12.5, 3.5); ctx.lineTo(-11, 1.2); ctx.lineTo(-9, 1.5);
    ctx.lineTo(-11, 7); ctx.lineTo(-9, 7); ctx.lineTo(-6, 2); ctx.closePath(); ctx.fill();
    ctx.restore();
  }

  function frame(now) {
    if (introAt == null) introAt = now;
    if (!dragging) {
      const k = Math.min(1, (now - introAt) / 1400);
      const e = 1 - Math.pow(1 - k, 3);
      if (k < 1) rot = d3.interpolate([-24, -44, 0], home)(e);
    }
    draw(now);
    requestAnimationFrame(frame);
  }

  function pick(ev) {
    const r = canvas.getBoundingClientRect();
    const x = ev.clientX - r.left, y = ev.clientY - r.top;
    let best = null, bd = 18;
    for (const d of dots) {
      if (!visible(d.at)) continue;
      const [px, py] = projection(d.at);
      const dist = Math.hypot(px - x, py - y);
      if (dist < bd) { bd = dist; best = d; }
    }
    return best;
  }

  async function init() {
    resize();
    addEventListener("resize", () => { resize(); if (REDUCED) draw(performance.now()); });
    d3.select(canvas).call(d3.drag()
      .on("start", () => { dragging = true; introAt = -1e9; })
      .on("drag", ev => {
        const k = 75 / projection.scale();
        rot = [rot[0] + ev.dx * k, Math.max(-80, Math.min(80, rot[1] - ev.dy * k)), 0];
        if (REDUCED) draw(performance.now());
      })
      .on("end", () => { dragging = false; }));
    canvas.addEventListener("wheel", ev => {
      ev.preventDefault();
      zoom = Math.max(1, Math.min(5, zoom * (ev.deltaY < 0 ? 1.12 : 1 / 1.12)));
      projection.scale(size * 0.47 * zoom);
      if (REDUCED) draw(performance.now());
    }, { passive: false });
    canvas.addEventListener("mousemove", ev => { const d = pick(ev); hover = d?.t.dest || null; canvas.style.cursor = d ? "pointer" : ""; });
    canvas.addEventListener("click", ev => {
      const d = pick(ev); if (!d) return;
      state.city = d.t.dest; state.week = null; render();
      document.getElementById("list").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
    });
    try {
      const world = await fetch("https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json").then(r => r.json());
      land = topojson.feature(world, world.objects.land);
      borders = topojson.mesh(world, world.objects.countries, (a, b) => a !== b);
    } catch { /* ocean-only globe still works */ }
    if (REDUCED) { rot = home; draw(performance.now()); } else requestAnimationFrame(frame);
  }
  return { init, setTrips };
})();

/* ---------- events ---------- */
document.addEventListener("click", e => {
  const tk = e.target.closest(".ticket"); if (tk) return openDetail(tk.dataset.id);
  const wk = e.target.closest(".week");
  if (wk) { state.week = state.week === wk.dataset.week ? null : wk.dataset.week; state.city = null; return render(); }
  const more = e.target.closest(".more"); if (more) { open.add(more.dataset.win); return render(); }
  if (e.target.closest("#clearF")) { state.week = null; state.city = null; return render(); }
  if (e.target.closest("[data-close]")) $("detail").close();
});
$("detail").addEventListener("click", e => { if (e.target === $("detail")) $("detail").close(); });
$("airport").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  state.airport = b.dataset.v;
  for (const x of e.currentTarget.querySelectorAll("button")) x.setAttribute("aria-pressed", x === b);
  render();
});
$("pMinus").addEventListener("click", () => { state.people = Math.max(1, state.people - 1); render(); });
$("pPlus").addEventListener("click", () => { state.people = Math.min(9, state.people + 1); render(); });
$("pearlsOnly").addEventListener("change", e => { state.pearlsOnly = e.target.checked; render(); });
$("max").addEventListener("input", e => { state.max = +e.target.value; $("maxOut").textContent = state.max; render(); });

/* ---------- boot ---------- */
(async () => {
  try {
    if (!window.d3) throw new Error("no d3");
    Globe.init();
  } catch { $("globeWrap").classList.add("failed"); }
  try {
    const r = await fetch("trips.json", { cache: "no-store" });
    if (!r.ok) throw new Error(r.status);
    DATA = await r.json();
  } catch {
    $("hero").innerHTML = `<h1><b>Brak danych.</b> Uruchom skanowanie: uv run python -m citybreak.run</h1>`;
    return;
  }
  if (!DATA.trips?.[0]?.access) {
    $("hero").innerHTML = `<h1><b>Dane są w starym formacie.</b> Uruchom skanowanie jeszcze raz.</h1>`;
    return;
  }
  state.people = DATA.scanned_for || 2;
  if (DATA.errors?.length) {
    $("warn").textContent = `Część cen się nie pobrała (${plural(DATA.errors.length, "błąd", "błędy", "błędów")}), więc lista może być niepełna.`;
    $("warn").hidden = false;
  }
  render();
  const fromHash = () => {
    const h = decodeURIComponent(location.hash.slice(1));
    if (h.startsWith("t=")) openDetail(h.slice(2));
  };
  fromHash();
  addEventListener("hashchange", fromHash);
})();

/* ---------- app install + push notifications ---------- */
const VAPID_PUBLIC = "BMSP7HRXMgNDX7EVYPaIurJMSwNlPB_KKDuYn_axbWqGnB6ON7TVp7KkvkBYxqd49ijmkfpn5qRkQ2NmnAxM8_s";
const b64urlToBytes = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")), c => c.charCodeAt(0));

(async function setupNotifications() {
  if (!("serviceWorker" in navigator)) return;
  const reg = await navigator.serviceWorker.register("sw.js").catch(() => null);
  const box = $("notify");
  if (!reg || !box) return;
  box.hidden = false;
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent);
  const text = $("nText"), btn = $("nBtn");
  if (!("PushManager" in window) || !("Notification" in window)) {
    text.textContent = ios && !standalone
      ? "Na iPhonie powiadomienia działają tylko z ikony na ekranie: w Safari wybierz Udostępnij, potem „Do ekranu początkowego”, otwórz aplikację z ikony i wróć tutaj."
      : "Ta przeglądarka nie obsługuje powiadomień. Na Androidzie otwórz stronę w Chrome.";
    btn.hidden = true;
    return;
  }
  const show = sub => {
    $("nSub").value = JSON.stringify(sub);
    $("nOut").hidden = false;
    btn.textContent = "Powiadomienia włączone na tym telefonie";
  };
  const existing = await reg.pushManager.getSubscription();
  if (existing) show(existing);
  if (!standalone) text.textContent += " Najpierw zainstaluj stronę jako aplikację: w Chrome menu ⋮, potem „Zainstaluj aplikację” (iPhone: Udostępnij, „Do ekranu początkowego”).";
  btn.addEventListener("click", async () => {
    try {
      if (await Notification.requestPermission() !== "granted") { text.textContent = "Bez zgody na powiadomienia nic nie przyjdzie. Zmienisz to w ustawieniach strony w przeglądarce."; return; }
      const ready = await navigator.serviceWorker.ready;
      const sub = await ready.pushManager.getSubscription()
        || await ready.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64urlToBytes(VAPID_PUBLIC) });
      show(sub);
    } catch (e) { text.textContent = `Nie udało się włączyć powiadomień: ${e.message}`; }
  });
  $("nCopy").addEventListener("click", () => navigator.clipboard?.writeText($("nSub").value).then(() => { $("nCopy").textContent = "Skopiowane"; }));
})();
