// Minimal offline shell cache: the app UI loads instantly; data always comes live from the server.
// Static assets are served cache-first and refreshed in the background (stale-while-revalidate);
// the HTML entry point is network-first so new versions are picked up immediately.
const CACHE = "kii-store-v10";
const SHELL = ["/", "/index.html", "/css/app.css", "/js/app.js", "/js/core.js", "/js/pages.js", "/js/mobile.js", "/js/simple.js", "/js/i18n.js", "/js/theme-init.js",
  "/vendor/mdi.css", "/vendor/html5-qrcode.min.js", "/fonts/inter.woff2", "/fonts/materialdesignicons-webfont.woff2", "/fonts/noto-naskh-arabic-400.ttf", "/fonts/noto-naskh-arabic-700.ttf",
  "/img/kiilogo.png", "/img/kii-logo-wide.png", "/img/kiiwp.png", "/img/icon-192.png", "/img/apple-touch-icon.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/")) return;
  const put = r => { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); return r; };
  if (url.pathname === "/" || url.pathname === "/index.html") {
    e.respondWith(fetch(e.request).then(put).catch(() => caches.match(e.request).then(r => r || caches.match("/"))));
    return;
  }
  e.respondWith(caches.match(e.request).then(hit => {
    const net = fetch(e.request).then(put).catch(() => hit || caches.match("/"));
    return hit || net;
  }));
});
