/* Service worker: installable app, works offline with the last scan, shows push notifications.
   Network first for everything of our own (a new scan or fix shows up at once), cache as a fallback.
   Bump VERSION when the shell list changes. */
const VERSION = "city-break-v2";
const SHELL = ["./", "./index.html", "./style.css", "./app.js", "./manifest.json", "./icon-192.png", "./icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(VERSION).then(c => Promise.all(SHELL.map(u => c.add(new Request(u, { cache: "reload" })).catch(() => {})))));
  self.skipWaiting();
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSION).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET") return;
  const own = url.origin === location.origin;
  const cdn = /(^|\.)(jsdelivr\.net|googleapis\.com|gstatic\.com)$/.test(url.hostname);
  if (!own && !cdn) return;            // weather API etc. stay live
  e.respondWith(
    fetch(e.request).then(r => {
      if (r.ok) { const copy = r.clone(); caches.open(VERSION).then(c => c.put(e.request, copy)); }
      return r;
    }).catch(() => caches.match(e.request, { ignoreSearch: url.pathname.endsWith("/") }))
  );
});

self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { d = { body: e.data && e.data.text() }; }
  e.waitUntil(self.registration.showNotification(d.title || "City Break", {
    body: d.body || "", icon: "icon-192.png", badge: "icon-192.png", tag: d.tag || "city-break",
    data: { url: d.url || "./" },
  }));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  // A new query string forces a full reload, so an app left open since yesterday loads today's
  // trips.json before opening the trip from the hash.
  const u = new URL(e.notification.data?.url || "./", self.registration.scope);
  u.searchParams.set("n", Date.now());
  const target = u.href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async ws => {
    const w = ws.find(c => c.url.startsWith(self.registration.scope));
    if (w) {
      try { await w.focus(); const n = await w.navigate(target); if (n) return; } catch { /* not controlled: open a new one */ }
    }
    return self.clients.openWindow(target);
  }));
});
