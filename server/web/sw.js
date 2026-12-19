// Minimal offline shell cache: the app UI loads instantly; data always comes live from the server.
const CACHE = "kii-store-v7";
const SHELL = ["/", "/index.html", "/css/app.css", "/js/app.js", "/js/core.js", "/js/pages.js", "/js/mobile.js", "/js/simple.js", "/js/i18n.js", "/js/theme-init.js",
  "/vendor/mdi.css", "/vendor/html5-qrcode.min.js", "/fonts/inter.woff2", "/fonts/materialdesignicons-webfont.woff2", "/fonts/noto-naskh-arabic-400.ttf", "/fonts/noto-naskh-arabic-700.ttf",
  "/img/kiilogo.png", "/img/kii-logo-wide.png", "/img/kiiwp.png", "/img/icon-192.png", "/img/apple-touch-icon.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request).then(r => r || caches.match("/"))));
});
